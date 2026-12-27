"""One blueprint per area of the API. create_app registers all of them."""
from . import auth, habits, health, home, tasks, users

BLUEPRINTS = (health.bp, auth.bp, users.bp, tasks.bp, home.bp, habits.bp)
