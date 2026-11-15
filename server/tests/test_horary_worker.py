import asyncio
import os
import sys

import pytest

from services.horary.config import HorarySettings
from services.horary.worker import (
    HoraryWorker, CapacityExhausted, CalculationTimeout, WorkerFailure, WorkerClosed,
)


def command(code):
    return (sys.executable, "-B", "-c", code)


async def wait_for_processes(worker, count):
    async with asyncio.timeout(5):
        while len(worker.process_ids) != count:
            await asyncio.sleep(0.01)


def assert_reaped(pids):
    for pid in pids:
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)


def test_real_calculation_in_process(tmp_path, horary_request, horary_completed):
    async def run():
        worker = HoraryWorker(HorarySettings(tmp_path / "db"))
        result = await worker.execute(horary_request)
        assert result.analysis == horary_completed.analysis
        assert result.analysis_sha256 == horary_completed.analysis_sha256
        assert result.analysis_authority["type"] == "CURRENT_RECALCULATION"
        assert result.analysis_authority["analysis_sha256"] == horary_completed.analysis_sha256
        assert result.analysis_authority["engine"] == horary_completed.analysis.engine.model_dump(mode="json")
        assert worker.active_count == 0 and not worker.process_ids
        await worker.shutdown()
    asyncio.run(run())


@pytest.mark.parametrize("code", ["raise RuntimeError('/private/secret/path')", "print('not json')"])
def test_process_exception_and_invalid_response_are_failures(tmp_path, horary_request, code):
    async def run():
        worker = HoraryWorker(HorarySettings(tmp_path / "db"), command=command(code))
        with pytest.raises(WorkerFailure):
            await worker.execute(horary_request)
        assert worker.active_count == 0 and not worker.process_ids
        await worker.shutdown()
    asyncio.run(run())


def test_capacity_is_bounded_without_waiting_queue_and_shutdown_reaps(tmp_path, horary_request):
    async def run():
        worker = HoraryWorker(HorarySettings(tmp_path / "db", max_workers=2),
                              command=command("import time; time.sleep(30)"))
        jobs = [asyncio.create_task(worker.execute(horary_request)) for _ in range(2)]
        await wait_for_processes(worker, 2)
        pids = worker.process_ids
        for _ in range(10):
            with pytest.raises(CapacityExhausted):
                await worker.execute(horary_request)
        assert worker.active_count == 2
        assert worker.process_ids == pids
        await worker.shutdown()
        results = await asyncio.gather(*jobs, return_exceptions=True)
        assert all(isinstance(result, asyncio.CancelledError) for result in results)
        assert worker.active_count == 0 and not worker.process_ids
        assert_reaped(pids)
        with pytest.raises(WorkerClosed):
            await worker.execute(horary_request)
        await worker.shutdown()
    asyncio.run(run())


def test_timeout_force_kills_reaps_and_reuses_capacity(tmp_path, horary_request):
    async def run():
        # Controlled child ignores TERM to exercise the bounded KILL fallback.
        worker = HoraryWorker(HorarySettings(tmp_path / "db", calculation_timeout_seconds=0.6),
            command=command("import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); time.sleep(30)"))
        for _ in range(2):
            job = asyncio.create_task(worker.execute(horary_request))
            await wait_for_processes(worker, 1)
            pids = worker.process_ids
            with pytest.raises(CalculationTimeout):
                await job
            assert worker.active_count == 0 and not worker.process_ids
            assert_reaped(pids)
        await worker.shutdown()
    asyncio.run(run())


def test_request_cancellation_reaps_even_if_cancelled_twice(tmp_path, horary_request):
    async def run():
        worker = HoraryWorker(HorarySettings(tmp_path / "db"),
            command=command("import signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); time.sleep(30)"))
        job = asyncio.create_task(worker.execute(horary_request))
        await wait_for_processes(worker, 1)
        await asyncio.sleep(0.1)
        pids = worker.process_ids
        job.cancel()
        await asyncio.sleep(0.01)
        job.cancel()
        with pytest.raises(asyncio.CancelledError):
            await job
        assert_reaped(pids)
        assert not worker.process_ids and worker.active_count == 0
        await worker.shutdown()
    asyncio.run(run())


def test_child_json_preserves_typed_engine_failure(tmp_path, horary_request):
    from services.horary.models import UnexpectedEngineFailure, IntegrationError
    failure = UnexpectedEngineFailure(error=IntegrationError(
        code="HORAR_UNEXPECTED_ENGINE_FAILURE", stage="chart",
        exception_type="ValueError", message="diagnostic only",
    ))
    async def run():
        worker = HoraryWorker(HorarySettings(tmp_path / "db"),
            command=command(f"import sys; sys.stdout.write({failure.model_dump_json()!r})"))
        assert await worker.execute(horary_request) == failure
        await worker.shutdown()
    asyncio.run(run())
