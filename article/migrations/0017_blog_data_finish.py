"""数据结构照搬 blog（第二部分）：补 Meta 排序，把暂存的旧字段数据迁入外键 / slug，
Image 改为 Photo，新增轮播模型，留言归属用户，删除标签表与自建用户表。"""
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


def link_article(apps, schema_editor):
    """栏目名 → 栏目外键；标题 → slug；作者名 → auth 用户（找不到则为空）"""
    Article = apps.get_model('article', 'Article')
    Category = apps.get_model('article', 'Category')
    User = apps.get_model('auth', 'User')
    cats = {c.name: c for c in Category.objects.all()}
    users = {u.username: u for u in User.objects.all()}
    used = set()
    for a in Article.objects.all():
        a.category = cats.get(a.category_name)
        a.author = users.get(a.author_name)
        a.slug = _unique_slug(used, slugify(a.title, allow_unicode=True) or 'post')
        # 旧文章没有占位图路径：有上传封面时留空，否则用默认占位图
        a.cover = '' if a.cover_image else 'img/cover-1.svg'
        a.save()


class Migration(migrations.Migration):

    dependencies = [
        ('article', '0016_blog_structure'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # 旧 Meta 排序仍引用已删除字段，先改掉
        migrations.AlterModelOptions(name='category', options={'ordering': ['order', 'id']}),
        migrations.AlterModelOptions(name='article', options={'ordering': ['-created_at']}),

        migrations.RunPython(link_article, migrations.RunPython.noop),
        migrations.AlterField(model_name='article', name='slug',
                              field=models.SlugField(allow_unicode=True, blank=True, max_length=140, unique=True,
                                                     verbose_name='URL 标识')),
        migrations.RemoveField(model_name='article', name='category_name'),
        migrations.RemoveField(model_name='article', name='author_name'),

        # ---- 图片表 → 图库照片 ----
        migrations.RenameModel(old_name='Image', new_name='Photo'),
        migrations.AlterModelOptions(name='photo', options={'ordering': ['order', '-created_at']}),
        migrations.AddField(model_name='photo', name='description',
                            field=models.CharField(blank=True, max_length=120, verbose_name='说明')),
        migrations.AddField(model_name='photo', name='order',
                            field=models.PositiveIntegerField(default=0, verbose_name='排序')),
        migrations.AddField(model_name='photo', name='category',
                            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                    related_name='photos', to='article.category', verbose_name='所属栏目')),
        migrations.RenameField(model_name='photo', old_name='publish_time', new_name='created_at'),
        migrations.AlterField(model_name='photo', name='created_at',
                              field=models.DateTimeField(blank=True, default=timezone.now, verbose_name='收录时间')),
        migrations.AlterField(model_name='photo', name='image',
                              field=models.FileField(max_length=200, upload_to='images/%Y/%m/', verbose_name='图片')),
        migrations.RemoveField(model_name='photo', name='views'),

        # ---- 首页轮播 ----
        migrations.CreateModel(
            name='CarouselSlide',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=120, verbose_name='单元标题')),
                ('order', models.PositiveIntegerField(default=0, help_text='数字越小越靠前', verbose_name='排序')),
                ('is_active', models.BooleanField(default=True, verbose_name='启用')),
                ('created_at', models.DateTimeField(blank=True, default=timezone.now, verbose_name='添加时间')),
            ],
            options={
                'verbose_name': '首页轮播单元',
                'verbose_name_plural': '首页轮播单元',
                'ordering': ['order', 'id'],
            },
        ),
        migrations.CreateModel(
            name='CarouselImage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('image', models.FileField(max_length=200, upload_to='banners/%Y/%m/', verbose_name='图片')),
                ('caption_title', models.CharField(blank=True, max_length=120, verbose_name='图片标题')),
                ('order', models.PositiveIntegerField(default=0, help_text='数字越小越靠前', verbose_name='单元内排序')),
                ('created_at', models.DateTimeField(blank=True, default=timezone.now, verbose_name='添加时间')),
                ('slide', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='images',
                                            to='article.carouselslide', verbose_name='所属单元')),
            ],
            options={
                'verbose_name': '轮播图片',
                'verbose_name_plural': '轮播图片',
                'ordering': ['order', 'id'],
            },
        ),

        # ---- 留言归属用户 ----
        migrations.AddField(model_name='message', name='user',
                            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                    related_name='messages',
                                                    to=settings.AUTH_USER_MODEL, verbose_name='留言用户')),

        # ---- 删除不再使用的表 ----
        migrations.DeleteModel(name='Tag'),
        migrations.DeleteModel(name='User'),
        migrations.DeleteModel(name='HomeBanner'),
        migrations.DeleteModel(name='CultureItem'),
        migrations.DeleteModel(name='HomeFeature'),
    ]
