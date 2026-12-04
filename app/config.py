import os


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    MAX_CONTENT_LENGTH = 3 * 1024 * 1024
    AI_ENABLED = os.environ.get('AI_ENABLED','false').lower()=='true'
    AI_PROVIDER = os.environ.get('AI_PROVIDER','gemini')
    AI_MODEL = os.environ.get('AI_MODEL','gemini-3.5-flash-lite')
    AI_API_KEY = os.environ.get('AI_API_KEY','')
    AI_DAILY_LIMIT_PER_USER = int(os.environ.get('AI_DAILY_LIMIT_PER_USER',20))
    AI_MONTHLY_LIMIT_PER_USER = int(os.environ.get('AI_MONTHLY_LIMIT_PER_USER',os.environ.get('AI_MONTHLY_LIMIT',300)))
    AI_TIMEOUT_SECONDS = int(os.environ.get('AI_TIMEOUT_SECONDS',45))
    AI_MAX_OUTPUT_TOKENS = int(os.environ.get('AI_MAX_OUTPUT_TOKENS',5000))

    MYSQL_HOST = os.environ.get("MYSQL_HOST", "mysql")
    MYSQL_USER = os.environ.get("MYSQL_USER", "sisplan_app")
    MYSQL_PASSWORD = os.environ.get("MYSQL_PASSWORD")
    MYSQL_DATABASE = os.environ.get("MYSQL_DATABASE", "sisplan_edu")
    MYSQL_PORT = int(os.environ.get("MYSQL_PORT", 3306))

    MONGO_URI = os.environ.get("MONGO_URI", "mongodb://mongo:27017/")
    MONGO_DATABASE = os.environ.get("MONGO_DATABASE", "sisplan_edu_nosql")
