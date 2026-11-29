from redis import Redis
from rq import Worker

from app import create_app


def run():
    app = create_app()
    connection = Redis.from_url(app.config["SESSION_REDIS_URL"])
    with app.app_context():
        Worker(["events"], connection=connection).work()


if __name__ == "__main__":
    run()
