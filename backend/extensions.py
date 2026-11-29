from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_migrate import Migrate
from flask_session import Session
from flask_socketio import SocketIO
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
migrate = Migrate()
server_session = Session()
limiter = Limiter(key_func=get_remote_address, default_limits=[])
socketio = SocketIO(async_mode="threading")
