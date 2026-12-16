"""The worker's loops: jobs run independently of each other and of delivery."""

import asyncio

from app import worker


async def test_a_failing_job_does_not_stop_the_ones_after_it(monkeypatch):
    ran: list[str] = []

    async def broken(services) -> None:
        ran.append("broken")
        raise RuntimeError("bug in a job")

    async def fine(services) -> None:
        ran.append("fine")

    monkeypatch.setattr(worker, "JOBS", (broken, fine, broken, fine))
    await worker.run_jobs()  # does not raise
    assert ran == ["broken", "fine", "broken", "fine"]


async def test_real_jobs_run_after_a_failing_one(monkeypatch):
    finalized: list[bool] = []

    async def broken(services) -> None:
        raise RuntimeError("bug in a job")

    async def finalize(services) -> None:
        finalized.append(True)
        await worker.finalize_attendance(services)

    monkeypatch.setattr(worker, "JOBS", (broken, *worker.JOBS[1:-1], finalize))
    await worker.run_jobs()
    assert finalized == [True]


async def test_slow_delivery_does_not_hold_back_the_jobs(monkeypatch):
    stop = asyncio.Event()
    jobs_ran = asyncio.Event()
    release = asyncio.Event()

    async def slow_delivery() -> None:
        await release.wait()

    async def jobs() -> None:
        jobs_ran.set()

    monkeypatch.setattr(worker, "deliver_notifications", slow_delivery)
    monkeypatch.setattr(worker, "run_jobs", jobs)
    running = asyncio.create_task(worker.run_forever(60, 0.01, stop))
    # Delivery is stuck, yet the jobs ran.
    await asyncio.wait_for(jobs_ran.wait(), timeout=2)

    # Stopping lets the delivery run finish and then returns.
    stop.set()
    await asyncio.sleep(0.05)
    assert not running.done()
    release.set()
    await asyncio.wait_for(running, timeout=2)
