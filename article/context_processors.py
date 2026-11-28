"""全站公共上下文：blog 侧栏数据 + home_blog 站点配置/导航/登录态。"""
from django.db.models import Count, Sum

from .models import Article, Category, FooterLink, NavMenu, Photo, SiteSetting
from .site_auth import site_user


def site_context(request):
    """把栏目、热门文章、标签云、统计数字注入每个模板。"""
    categories = Category.objects.annotate(article_count=Count('articles'))

    hot_articles = list(
        Article.objects.select_related('category').order_by('-views')[:5]
    )

    tag_counter = {}
    for raw in Article.objects.values_list('tags', flat=True):
        for tag in (raw or '').replace('，', ',').split(','):
            tag = tag.strip()
            if tag:
                tag_counter[tag] = tag_counter.get(tag, 0) + 1
    popular_tags = sorted(tag_counter.items(), key=lambda kv: (-kv[1], kv[0]))[:12]

    stats = {
        'articles': Article.objects.count(),
        'categories': Category.objects.count(),
        'photos': Photo.objects.count(),
        'views': Article.objects.aggregate(total=Sum('views'))['total'] or 0,
    }

    site = site_user(request)
    site_setting = SiteSetting.objects.first()
    return {
        # blog 侧栏
        'categories': categories,
        'hot_articles': hot_articles,
        'popular_tags': popular_tags,
        'stats': stats,
        'site_authed': site is not None,
        'site_user': site,
        # home_blog 站点配置
        'site_setting': site_setting,
        'nav_menus': NavMenu.objects.all(),
        'footer_links': FooterLink.objects.all(),
        'username': site.username if site is not None else '',
        'title': (site_setting.logo_text if site_setting else '朱朱博客'),
    }
