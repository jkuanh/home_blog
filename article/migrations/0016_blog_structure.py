"""数据结构照搬 blog：栏目 slug/简介/排序，文章外键栏目 + 字符串标签 + auth 作者 + slug，
Image 改为 Photo，新增轮播模型，留言归属用户，删除标签表与自建用户表。
旧字段的数据通过 RunPython 迁入新字段。
"""
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
from django.utils import timezone
from django.utils.text import slugify


def _unique_slug(existing, base):
    base = base or 'item'
    slug, n = base, 2
    while slug in existing:
        slug = f'{base}-{n}'
        n += 1
    existing.add(slug)
    return slug


def fill_category(apps, schema_editor):
    Category = apps.get_model('article', 'Category')
    used = set()
    for c in Category.objects.all():
        c.order = c.sort_order or 0
        c.slug = _unique_slug(used, slugify(c.name, allow_unicode=True) or 'cat')
        c.save()


def copy_article(apps, schema_editor):
    """把旧字符串栏目 / 多对多标签 / 字符串作者暂存到临时字段"""
    Article = apps.get_model('article', 'Article')
    for a in Article.objects.all():
        a.category_name = a.category or ''
        a.tags_str = ','.join(a.tags.values_list('name', flat=True)) if a.tags else ''
        a.author_name = a.author or ''
        a.save()


class Migration(migrations.Migration):

    dependencies = [
        ('article', '0015_article_summary'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # ---- 栏目：补 slug / 简介 / 排序，去掉 url / sort_order ----
        migrations.AddField(model_name='category', name='order',
                            field=models.PositiveIntegerField(default=0, verbose_name='排序')),
        migrations.AddField(model_name='category', name='intro',
                            field=models.CharField(blank=True, max_length=120, verbose_name='栏目简介')),
        migrations.AddField(model_name='category', name='slug',
                            field=models.SlugField(allow_unicode=True, blank=True, max_length=30, verbose_name='标识')),
        migrations.RunPython(fill_category, migrations.RunPython.noop),
        migrations.AlterField(model_name='category', name='slug',
                              field=models.SlugField(allow_unicode=True, max_length=30, unique=True, verbose_name='标识')),
        migrations.RemoveField(model_name='category', name='url'),
        migrations.RemoveField(model_name='category', name='sort_order'),

        # ---- 文章：先暂存旧字段 ----
        migrations.AddField(model_name='article', name='category_name',
                            field=models.CharField(blank=True, default='', max_length=20)),
        migrations.AddField(model_name='article', name='tags_str',
                            field=models.CharField(blank=True, default='', max_length=120)),
        migrations.AddField(model_name='article', name='author_name',
                            field=models.CharField(blank=True, default='', max_length=50)),
        migrations.RunPython(copy_article, migrations.RunPython.noop),

        # 栏目：字符串 → 外键
        migrations.RemoveField(model_name='article', name='category'),
        migrations.AddField(model_name='article', name='category',
                            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                                    related_name='articles', to='article.category', verbose_name='所属栏目')),
        # 标签：多对多 → 逗号分隔字符串
        migrations.RemoveField(model_name='article', name='tags'),
        migrations.RenameField(model_name='article', old_name='tags_str', new_name='tags'),
        # 作者：字符串 → auth 用户外键
        migrations.RemoveField(model_name='article', name='author'),
        migrations.AddField(model_name='article', name='author',
                            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                    related_name='articles',
                                                    to=settings.AUTH_USER_MODEL, verbose_name='作者')),

        # 时间字段：publish_time → created_at，补 updated_at
        migrations.RenameField(model_name='article', old_name='publish_time', new_name='created_at'),
        migrations.AlterField(model_name='article', name='created_at',
                              field=models.DateTimeField(default=timezone.now, verbose_name='发布时间')),
        migrations.AddField(model_name='article', name='updated_at',
                            field=models.DateTimeField(auto_now=True, verbose_name='更新时间')),
        # slug / 首页推荐 / 封面占位路径
        migrations.AddField(model_name='article', name='slug',
                            field=models.SlugField(allow_unicode=True, blank=True, max_length=140, verbose_name='URL 标识')),
        migrations.AddField(model_name='article', name='is_featured',
                            field=models.BooleanField(default=False, verbose_name='首页推荐')),
        # 封面：上传字段改名 cover_image，新增占位图路径 cover
        migrations.RenameField(model_name='article', old_name='cover', new_name='cover_image'),
        migrations.AlterField(model_name='article', name='cover_image',
                              field=models.FileField(blank=True, max_length=200, null=True,
                                                     upload_to='covers/%Y/%m/', verbose_name='封面图片')),
        migrations.AddField(model_name='article', name='cover',
                            field=models.CharField(blank=True, default='img/cover-1.svg', max_length=200, verbose_name='封面路径')),
    ]
