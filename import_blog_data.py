"""把本地 blog 工程（sqlite）的演示数据导入 home_blog（MySQL）。

用法（在 home_blog 目录下）：
    Get-Content import_blog_data.py -Raw | python manage.py shell

规则：
- 栏目按「名称」匹配：已存在则更新 slug / 简介 / 排序，不存在则新建；
- 用户按「用户名」匹配：不存在则新建（连同原密码哈希一起搬过来）；
- 文章 / 图库照片按「标题」去重，重复的跳过，可反复执行。
"""
import os
import sqlite3
from datetime import datetime

from django.contrib.auth.models import User
from django.utils import timezone

from article.models import Article, Category, Photo

BLOG_DB = r'C:\Users\jkuan\kuang\blog\db.sqlite3'


def _dt(value):
    """sqlite 的 'YYYY-MM-DD HH:MM:SS' → 带时区的 datetime"""
    if not value:
        return timezone.now()
    value = str(value).split('.')[0]
    return timezone.make_aware(datetime.strptime(value, '%Y-%m-%d %H:%M:%S'))


def _cols(cur, table):
    cur.execute(f'PRAGMA table_info({table})')
    return [r[1] for r in cur.fetchall()]


def _rows(cur, table):
    cols = _cols(cur, table)
    cur.execute(f'SELECT * FROM {table}')
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def main():
    if not os.path.exists(BLOG_DB):
        print('找不到 blog 数据库：', BLOG_DB)
        return
    conn = sqlite3.connect(BLOG_DB)
    cur = conn.cursor()

    # 1. 用户（作者用）
    users = {}
    for row in _rows(cur, 'auth_user'):
        u, created = User.objects.get_or_create(
            username=row['username'],
            defaults={
                'email': row.get('email') or '',
                'password': row.get('password') or '',
                'is_staff': bool(row.get('is_staff')),
                'is_superuser': bool(row.get('is_superuser')),
                'first_name': row.get('first_name') or '',
                'last_name': row.get('last_name') or '',
                'date_joined': _dt(row.get('date_joined')),
            },
        )
        users[row['id']] = u
        print('用户', u.username, '新建' if created else '已存在')

    # 2. 栏目
    cats = {}
    for row in _rows(cur, 'home_category'):
        c, created = Category.objects.get_or_create(
            name=row['name'],
            defaults={'slug': row['slug']},
        )
        c.slug, c.intro, c.order = row['slug'], row.get('intro') or '', row.get('order') or 0
        c.save()
        cats[row['id']] = c
        print('栏目', c.name, c.slug, '新建' if created else '更新')

    # 3. 文章
    n_new = n_skip = 0
    for row in _rows(cur, 'home_article'):
        if Article.objects.filter(title=row['title']).exists():
            n_skip += 1
            continue
        Article.objects.create(
            title=row['title'],
            slug=row['slug'],
            category=cats.get(row.get('category_id')),
            summary=row.get('summary') or '',
            content=row.get('content') or '',
            cover=row.get('cover') or 'img/cover-1.svg',
            tags=row.get('tags') or '',
            author=users.get(row.get('author_id')),
            is_featured=bool(row.get('is_featured')),
            views=row.get('views') or 0,
            created_at=_dt(row.get('created_at')),
            updated_at=_dt(row.get('updated_at') or row.get('created_at')),
        )
        n_new += 1
    print(f'文章：导入 {n_new} 篇，跳过 {n_skip} 篇')

    # 4. 图库照片
    n_new = n_skip = 0
    for row in _rows(cur, 'home_photo'):
        if Photo.objects.filter(title=row['title']).exists():
            n_skip += 1
            continue
        Photo.objects.create(
            title=row['title'],
            image=row.get('image') or '',
            description=row.get('description') or '',
            category=cats.get(row.get('category_id')),
            order=row.get('order') or 0,
            created_at=_dt(row.get('created_at')),
        )
        n_new += 1
    print(f'图库：导入 {n_new} 张，跳过 {n_skip} 张')

    print('完成：栏目', Category.objects.count(), '文章', Article.objects.count(),
          '图库', Photo.objects.count(), '用户', User.objects.count())
    conn.close()


main()
