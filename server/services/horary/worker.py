"""Bounded, queue-free subprocess execution. Children never import app.py."""

import asyncio
import logging
import os
from pathlib import Path
import sys

from pydantic import TypeAdapter

# HORAR_RUNTIME_EXPERT_SEMANTICS_V1
from horar_runtime_pin_v1 import pin_engine as _horar_pin_engine_v1, ENGINE_ROOT as _HORAR_ENGINE_ROOT
_horar_pin_engine_v1()

from .config import HorarySettings
from .models import HoraryAnalysisRequest, HoraryAnalysisResult, ChartCalculationRequest, parse_stored_request

logger = logging.getLogger(__name__)


class CapacityExhausted(Exception):
    pass


class CalculationTimeout(Exception):
    pass


class WorkerFailure(Exception):
    pass


class WorkerClosed(WorkerFailure):
    pass


class HoraryWorker:
    def __init__(self, settings: HorarySettings, *, command: tuple[str, ...] | None = None):
        # command is an internal test seam, never request/environment input.
        self.max_workers = settings.max_workers
        self.timeout = settings.calculation_timeout_seconds
        self._command = command or (sys.executable, "-B", "-m", __name__, "--child")
        self._jobs: set[asyncio.Task] = set()
        self._processes: set[asyncio.subprocess.Process] = set()
        self._closed = False
        self._loop = None

    @property
    def active_count(self):
        return len(self._jobs)

    @property
    def process_ids(self):
        return tuple(process.pid for process in self._processes)

    async def execute(self, request: HoraryAnalysisRequest) -> HoraryAnalysisResult:
        if self._closed:
            raise WorkerClosed("Horary worker is closed")
        loop = asyncio.get_running_loop()
        if self._loop is not None and self._loop is not loop:
            raise WorkerFailure("Horary worker belongs to another event loop")
        self._loop = loop
        # No await between checking capacity and reserving the job slot.
        if len(self._jobs) >= self.max_workers:
            raise CapacityExhausted("Horary calculation capacity exhausted")
        job = asyncio.create_task(self._calculate(request.model_dump_json()))
        self._jobs.add(job)
        try:
            return await asyncio.wait_for(asyncio.shield(job), timeout=self.timeout)
        except TimeoutError as exc:
            self._cancel_once(job)
            await self._drain(job)
            raise CalculationTimeout("Horary calculation timed out") from exc
        except asyncio.CancelledError:
            self._cancel_once(job)
            await self._drain(job)
            raise
        finally:
            self._jobs.discard(job)

    @staticmethod
    def _cancel_once(job):
        # Repeated request/shutdown cancellation must not interrupt child cleanup.
        if not job.done() and not job.cancelling():
            job.cancel()

    @staticmethod
    async def _drain(job):
        while not job.done():
            try:
                await asyncio.shield(job)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        if not job.cancelled():
            job.exception()  # Retrieve diagnostics if the caller was cancelled.

    @staticmethod
    async def _reap(process):
        if process.returncode is None:
            try:
                process.terminate()
            except ProcessLookupError:
                pass
            try:
                await asyncio.wait_for(process.wait(), timeout=0.25)
            except TimeoutError:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
        await process.wait()

    async def _calculate(self, request_json):
        environment = os.environ.copy()
        server = str(Path(__file__).resolve().parents[2])
        environment["PYTHONPATH"] = os.pathsep.join(
            part for part in (str(_HORAR_ENGINE_ROOT), server, environment.get("PYTHONPATH")) if part
        )
        process = None
        spawn = asyncio.create_task(asyncio.create_subprocess_exec(
            *self._command, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            env=environment,
        ))
        try:
            try:
                # If cancellation races process creation, obtain its handle so
                # the finally block can terminate and reap it before release.
                process = await asyncio.shield(spawn)
            except asyncio.CancelledError:
                process = await spawn
                raise
            self._processes.add(process)
            stdout, stderr = await process.communicate(request_json.encode("utf-8"))
            if process.returncode != 0:
                logger.error("Horary child exit=%s stderr=%r", process.returncode, stderr[-4000:])
                raise WorkerFailure("Horary calculation process failed")
            try:
                return TypeAdapter(HoraryAnalysisResult).validate_json(stdout)
            except Exception as exc:
                # HORAR_WORKER_PROJECTION_WIRE_V83
                # Explain a failed strict comparison without dumping private
                # request/analysis contents or accepting an invalid result.
                from .worker_projection_diagnostics_v83 import diagnose
                logger.error("HORAR_WIRE_V83 %s", diagnose(stdout))
                logger.exception("Invalid horary child response")
                raise WorkerFailure("Invalid horary calculation response") from exc
        except OSError as exc:
            logger.exception("Cannot start horary calculation process")
            raise WorkerFailure("Cannot start horary calculation process") from exc
        finally:
            if process is not None:
                cleanup = asyncio.create_task(self._reap(process))
                try:
                    await asyncio.shield(cleanup)
                except asyncio.CancelledError:
                    await cleanup
                    raise
                finally:
                    self._processes.discard(process)

    async def shutdown(self):
        self._closed = True
        jobs = tuple(self._jobs)
        for job in jobs:
            self._cancel_once(job)
        for job in jobs:
            await self._drain(job)
        self._jobs.difference_update(jobs)


def _child_main():
    _horar_pin_engine_v1()
    from .adapter import analyze

    from .calculation import calculate

    request = parse_stored_request(sys.stdin.buffer.read())
    result = calculate(request) if isinstance(request, ChartCalculationRequest) else analyze(request)
    sys.stdout.write(result.model_dump_json())


if __name__ == "__main__":
    if sys.argv[1:] != ["--child"]:
        raise SystemExit("Expected --child")
    _child_main()
