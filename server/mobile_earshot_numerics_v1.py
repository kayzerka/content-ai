"""Validated FFT compatibility for the isolated Earshot process.

Some legacy Intel builds return nonfinite NumPy FFTs on perfectly finite
inputs. Use the independent SciPy FFT implementation only if it passes
numerical checks. Never replace invalid embeddings with invented values.
"""
import functools
import math
import warnings

NUMERICS_CONTRACT = 1
TRANSFORMS = ("fft", "ifft", "rfft", "irfft", "fft2", "ifft2",
              "rfft2", "irfft2", "fftn", "ifftn", "rfftn", "irfftn",
              "hfft", "ihfft")


def verify_fft(backend):
    """Check known analytical spectra, inverse transforms and batched axes."""
    import numpy as np
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        for dtype in (np.float32, np.float64):
            for n in (1024, 1025, 4096):
                t = np.arange(n, dtype=np.float64)
                a = np.cos(2 * math.pi * 13 * t / n).astype(dtype)
                expected = np.zeros(n // 2 + 1, dtype=np.complex128)
                expected[13] = n / 2
                r = backend.rfft(a)
                if not np.all(np.isfinite(r)):
                    raise RuntimeError(f"rfft nonfinite ({dtype}, n={n})")
                np.testing.assert_allclose(r, expected, rtol=2e-5, atol=2e-5 * n)
                np.testing.assert_allclose(backend.irfft(r, n=n), a, rtol=2e-5, atol=2e-5)
                z = backend.fft(a)
                full = np.zeros(n, dtype=np.complex128)
                full[13] = full[-13] = n / 2
                np.testing.assert_allclose(z, full, rtol=2e-5, atol=2e-5 * n)
                np.testing.assert_allclose(backend.ifft(z), a, rtol=2e-5, atol=2e-5)
                batch = np.stack((a, 2*a), axis=1)
                np.testing.assert_allclose(
                    backend.rfft(batch, axis=0), np.stack((expected, 2*expected), axis=1),
                    rtol=2e-5, atol=2e-5*n)
        impulse = np.zeros((8, 16))
        impulse[0, 0] = 1.0
        np.testing.assert_allclose(backend.fft2(impulse), np.ones((8, 16)))
        np.testing.assert_allclose(backend.rfft2(impulse), np.ones((8, 9)))
        np.testing.assert_allclose(backend.ifft2(backend.fft2(impulse)), impulse, atol=1e-10)
        np.testing.assert_allclose(backend.irfft2(backend.rfft2(impulse)), impulse, atol=1e-10)
        np.testing.assert_allclose(backend.ifftn(backend.fftn(impulse)), impulse, atol=1e-10)
        np.testing.assert_allclose(backend.irfftn(backend.rfftn(impulse)), impulse, atol=1e-10)
        h = np.array([1., 2., 3., 2.])
        np.testing.assert_allclose(backend.hfft(backend.ihfft(h)), h, atol=1e-10)


def _adapter(function):
    # NumPy 2 exposes out=; SciPy returns a fresh array. Keep that contract
    # without changing FFT length, axes, normalization or frequency bins.
    @functools.wraps(function)
    def transform(*args, out=None, **kwargs):
        result = function(*args, **kwargs)
        if out is not None:
            out[...] = result
            return out
        return result
    return transform


def configure_fft():
    import numpy as np
    from scipy import fft as scipy_fft
    try:
        verify_fft(np.fft)
    except (RuntimeError, ValueError, AssertionError, RuntimeWarning) as exc:
        print(f"Earshot: native NumPy FFT failed: {exc}", flush=True)
        try:
            verify_fft(scipy_fft)
        except (RuntimeError, ValueError, AssertionError, RuntimeWarning) as second:
            raise RuntimeError(
                f"Neither NumPy nor SciPy FFT passes numerical checks: {second}"
            ) from second
        for name in TRANSFORMS:
            setattr(np.fft, name, _adapter(getattr(scipy_fft, name)))
        verify_fft(np.fft)
        return "scipy"
    # Earshot and librosa also use SciPy directly.
    verify_fft(scipy_fft)
    return "numpy"


def require_finite_json(value, path="$"):
    """Fail with the actual field path rather than hiding a nonfinite score."""
    if isinstance(value, float) and not math.isfinite(value):
        raise RuntimeError(f"Earshot returned a nonfinite value at {path}: {value}")
    if isinstance(value, dict):
        for key, child in value.items():
            require_finite_json(child, f"{path}.{key}")
    elif isinstance(value, (list, tuple)):
        for i, child in enumerate(value):
            require_finite_json(child, f"{path}[{i}]")
