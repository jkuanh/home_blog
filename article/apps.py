from django.apps import AppConfig


# 配置应用的地方
class ArticleConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'article'
    verbose_name = "列表管理"
