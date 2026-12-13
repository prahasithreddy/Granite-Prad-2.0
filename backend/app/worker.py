import asyncio
import logging
import signal

from app.core.config import Settings
from app.core.database import make_engine, make_sessions, now
from app.models import SystemConfig
from app.services.jobs import claim, execute


async def run():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = Settings()
    engine = make_engine(settings)
    sessions = make_sessions(engine)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    try:
        for event in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(event, stop.set)
    except NotImplementedError:
        def _handle_signal(sig, frame):
            stop.set()

        for event in (signal.SIGTERM, signal.SIGINT):
            signal.signal(event, _handle_signal)
    try:
        while not stop.is_set():
            with sessions() as db:
                heartbeat = db.get(SystemConfig, "worker_heartbeat")
                if not heartbeat:
                    heartbeat = SystemConfig(key="worker_heartbeat", value={})
                    db.add(heartbeat)
                heartbeat.updated_at = now()
                db.commit()
            claimed = claim(sessions)
            if claimed:
                await execute(sessions, *claimed, settings=settings)
            try:
                await asyncio.wait_for(stop.wait(), timeout=10 if claimed else 2)
            except TimeoutError:
                pass
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except (KeyboardInterrupt, SystemExit):
        pass