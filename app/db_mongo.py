from pymongo import MongoClient

_mongo_db = None


def init_mongo(app):
    global _mongo_db
    client = MongoClient(app.config["MONGO_URI"], serverSelectionTimeoutMS=5000,
                         connectTimeoutMS=5000, socketTimeoutMS=5000)
    _mongo_db = client[app.config["MONGO_DATABASE"]]


def get_mongo():
    return _mongo_db
