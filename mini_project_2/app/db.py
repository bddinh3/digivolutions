"""MongoDB connection for CareerHub.

The host and port come from environment variables, so the same code works inside Docker
(MONGO_HOST=mongodb, the service name in docker-compose.yml) and on your own machine (localhost).
"""

import os

from pymongo import MongoClient

MONGO_HOST = os.environ.get("MONGO_HOST", "localhost")
MONGO_PORT = int(os.environ.get("MONGO_PORT", 27017))

# give up after 3 seconds if MongoDB can't be reached, instead of hanging for the default 30
client = MongoClient(host=MONGO_HOST, port=MONGO_PORT, serverSelectionTimeoutMS=3000)
db = client.careerhub

# the three collections in the schema
jobs = db.jobs
companies = db.companies
industries = db.industries
