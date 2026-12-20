"""La mémoire libérée par le serveur web est rendue au système (`memory`)."""

import pytest

from . import memory, progress


@pytest.fixture
def trims(monkeypatch):
    calls = []
    monkeypatch.setattr(memory, "_trim", lambda: calls.append(1))
    monkeypatch.setattr(memory, "_last", 0.0)
    return calls


class TestRelease:
    def test_not_more_often_than_every(self, trims, monkeypatch):
        clock = [1000.0]
        monkeypatch.setattr(memory.time, "monotonic", lambda: clock[0])
        memory.release()
        memory.release()
        assert len(trims) == 1
        clock[0] += memory.EVERY
        memory.release()
        assert len(trims) == 2

    def test_forced_release_does_not_wait(self, trims):
        memory.release()
        memory.release(force=True)
        assert len(trims) == 2

    def test_without_glibc_nothing_happens(self, monkeypatch):
        def missing(name):
            raise OSError(name)

        monkeypatch.setattr(memory, "_libc", None)
        monkeypatch.setattr(memory.ctypes, "CDLL", missing)
        memory.release(force=True)
        memory.release(force=True)
        assert memory._libc is False

    @pytest.mark.django_db
    def test_a_finished_request_releases(self, trims, client):
        client.get("/api/auth/me/")
        assert len(trims) == 1

    @pytest.mark.django_db
    def test_a_new_merge_releases_at_once(self, trims):
        memory.release()
        progress.latest_snapshots()
        assert len(trims) == 2
