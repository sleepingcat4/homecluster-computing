import os
from cluster import create_app
app=create_app(os.environ.get('STATE_DB','/var/lib/homecluster/state.sqlite3'),os.environ.get('ADMIN_API_KEY',''))
