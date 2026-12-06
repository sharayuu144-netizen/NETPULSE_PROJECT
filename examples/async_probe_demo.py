import asyncio
import time

from app.services.probe import simulate_device_probe


async def run_sequential(device_ids: list[str]) -> list[dict]:
    results = []
    for device_id in device_ids:
        results.append(await simulate_device_probe(device_id))
    return results


async def run_concurrent(device_ids: list[str]) -> list[dict]:
    return await asyncio.gather(*(simulate_device_probe(device_id) for device_id in device_ids))


async def main() -> None:
    device_ids = ["RTR-DEMO-1", "SW-DEMO-2", "SERVER-DEMO-3"]

    started = time.perf_counter()
    sequential = await run_sequential(device_ids)
    sequential_seconds = time.perf_counter() - started

    started = time.perf_counter()
    concurrent = await run_concurrent(device_ids)
    concurrent_seconds = time.perf_counter() - started

    print("Sequential results:")
    print(sequential)
    print(f"Sequential elapsed: {sequential_seconds:.3f} seconds")
    print("Concurrent results:")
    print(concurrent)
    print(f"Concurrent elapsed: {concurrent_seconds:.3f} seconds")


if __name__ == "__main__":
    asyncio.run(main())
