"""首页、栏目、图库、详情、搜索、留言、登录注册视图。

blog 共有部分按 blog 工程实现；商城、旅拍、视频、投稿、用户中心、留言板
为 home_blog 自有模块，在文件后半段保留。
"""
import os
import re
import time
from html import unescape
from uuid import uuid4

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import (
    authenticate, get_user_model, login as auth_login, logout as auth_logout,
    update_session_auth_hash,
)
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.paginator import Paginator
from django.core.validators import validate_email
from django.db.models import F, Q, Sum
from django.http import HttpResponse, JsonResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.html import escape
from django.utils.http import url_has_allowed_host_and_scheme
from django.urls import reverse
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from .captcha import (
    REGISTER_SESSION_KEY, RESET_SESSION_KEY, SESSION_KEY,
    clear_code, ensure_code, render as render_captcha,
)
from .email_code import (
    CODE_TTL, COOLDOWN, clear as clear_email_code, cooldown_left,
    issue as issue_email_code, send_code as send_email_code,
)
from .forms import (
    ASCII_EMAIL_RE, LoginForm, PasswordChangeForm, PasswordResetForm, RegisterForm,
)
from .models import (
    Article, AuthorProfile, CarouselImage, Category, FooterLink, Message, NavMenu,
    Photo, Product, ProductImage, SiteSetting, Travel, Video, tag_names,
)
from .site_auth import is_site_authed, mark_site_login, site_user

CAPTCHA_KEYS = {
    'login': SESSION_KEY,
    'register': REGISTER_SESSION_KEY,
    'reset': RESET_SESSION_KEY,
}

PAGE_SIZE = 6

# 留言页：每页条数 / 内容长度上限 / 同一会话两次留言的最短间隔（秒，防刷）
MESSAGE_PAGE_SIZE = 10
MESSAGE_MAX_LENGTH = 1000
MESSAGE_MIN_INTERVAL = 60
MESSAGE_LAST_KEY = 'message_last_time'


def _paginate(request, queryset, per_page=PAGE_SIZE):
    paginator = Paginator(queryset, per_page)
    return paginator.get_page(request.GET.get('page'))


# ===================== blog 共有页面 =====================

def index(request):
    """首页：后台上传多图轮播单元 + 最新文章列表 + 左右侧栏。"""
    articles = Article.objects.select_related('category').all()
    banners = CarouselImage.objects.filter(slide__is_active=True) \
        .select_related('slide').order_by('slide__order', 'slide__id', 'order', 'id')[:12]

    context = {
        'page_obj': _paginate(request, articles),
        'banners': banners,
        'total': articles.count(),
        'nav': 'index',
    }
    return render(request, 'home/index.html', context)


def article_detail(request, slug):
    article = get_object_or_404(
        Article.objects.select_related('category', 'author'), slug=slug
    )
    Article.objects.filter(pk=article.pk).update(views=F('views') + 1)
    article.views += 1

    related = (
        Article.objects.select_related('category')
            .filter(category=article.category)
            .exclude(pk=article.pk)[:3]
    )
    context = {
        'article': article,
        'related': related,
        'nav': 'index',
    }
    return render(request, 'home/article_detail.html', context)


def detail(request, a_id):
    """旧路由：按文章 id 进入详情（兼容既有链接）。"""
    article = get_object_or_404(
        Article.objects.select_related('category', 'author'), id=a_id
    )
    return redirect('home:article', slug=article.slug)


def category(request, slug):
    """栏目页：新闻 / 文化 / 影像 / 生活 / 随笔 通用。"""
    cat = get_object_or_404(Category, slug=slug)
    articles = Article.objects.select_related('category').filter(category=cat)
    context = {
        'category_obj': cat,
        'page_obj': _paginate(request, articles),
        'total': articles.count(),
        'nav': cat.slug,
    }
    return render(request, 'home/category.html', context)


def category_page(request, name):
    """旧栏目入口：按栏目名或 slug 进入栏目页。"""
    cat = get_object_or_404(Category, Q(name=name) | Q(slug=name))
    return redirect('home:category', slug=cat.slug)


def gallery(request):
    """图片页：图库瀑布流 + 点击放大。"""
    photos = Photo.objects.select_related('category').all()
    context = {
        'photos': photos,
        'total': photos.count(),
        'nav': 'gallery',
    }
    return render(request, 'home/gallery.html', context)


# 兼容旧视图名
Images = gallery
traveled = lambda request: redirect('home:gallery')  # noqa: E731


def about(request):
    """简介页。"""
    profile = AuthorProfile.objects.first()
    return render(request, 'home/about.html', {'nav': 'about', 'profile': profile})


def news(request):
    """新闻页（固定 news 栏目）。"""
    return category(request, 'news')


def culture(request):
    """文化页（固定 culture 栏目）。"""
    return category(request, 'culture')


def search(request):
    """站内搜索：标题、摘要、正文、标签。"""
    q = request.GET.get('q', '').strip()
    results = Article.objects.none()
    if q:
        results = Article.objects.select_related('category').filter(
            Q(title__icontains=q)
            | Q(summary__icontains=q)
            | Q(content__icontains=q)
            | Q(tags__icontains=q)
        )
    context = {
        'q': q,
        'page_obj': _paginate(request, results),
        'total': results.count() if q else 0,
        'nav': '',
    }
    return render(request, 'home/search.html', context)


# ===================== 认证（Django auth + 表单校验） =====================

def login_view(request):
    """登录页（含 4 位数字验证码）。"""
    if is_site_authed(request):
        return redirect('home:index')

    next_url = request.GET.get('next') or request.POST.get('next') or ''
    if request.method == 'POST':
        form = LoginForm(request, data=request.POST)
        if form.is_valid():
            clear_code(request)
            user = form.get_user()
            auth_login(request, user)
            mark_site_login(request)
            if not form.cleaned_data.get('remember'):
                request.session.set_expiry(0)
            else:
                request.session.set_expiry(60 * 60 * 24 * 7)
            messages.success(request, f'欢迎回来，{user.username}！')
            if next_url and url_has_allowed_host_and_scheme(
                    next_url, allowed_hosts={request.get_host()},
                    require_https=request.is_secure()):
                return redirect(next_url)
            return redirect('home:index')
        ensure_code(request, force=True)
        messages.error(request, '登录失败，请检查填写内容。')
    else:
        form = LoginForm(request)
        ensure_code(request)

    return render(request, 'accounts/login.html', {'form': form, 'next': next_url, 'nav': ''})


# 兼容旧路由名
login = login_view


def captcha_image(request, kind='login'):
    """输出验证码图片；带 ?refresh=1 时强制换一张。"""
    key = CAPTCHA_KEYS.get(kind, SESSION_KEY)
    code = ensure_code(request, key=key, force=request.GET.get('refresh') == '1')
    response = HttpResponse(render_captcha(code), content_type='image/png')
    response['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response['Pragma'] = 'no-cache'
    response['Expires'] = '0'
    return response


def register_view(request):
    """注册页：先校验邮箱验证码，通过后创建账号并自动登录。"""
    if is_site_authed(request):
        return redirect('home:index')

    if request.method == 'POST':
        form = RegisterForm(request, request.POST)
        if form.is_valid():
            user = form.save()
            clear_email_code(request)
            clear_code(request, REGISTER_SESSION_KEY)
            auth_login(request, user)
            mark_site_login(request)
            messages.success(request, f'注册成功，欢迎加入！你的用户名是 {user.username}。')
            return redirect('home:index')
        ensure_code(request, key=REGISTER_SESSION_KEY, force=True)
        messages.error(request, '注册信息有误，请按提示修改。')
    else:
        form = RegisterForm(request)
        ensure_code(request, key=REGISTER_SESSION_KEY)

    return render(request, 'accounts/register.html', {'form': form, 'nav': ''})


register = register_view


@require_POST
def send_register_code(request):
    """给注册邮箱发验证码（AJAX 调用）。"""
    email = (request.POST.get('email') or '').strip().lower()
    if not email.isascii() or not ASCII_EMAIL_RE.match(email):
        return JsonResponse({
            'ok': False,
            'message': '邮箱只能使用英文、数字和常见符号，请填写英文地址。',
        }, status=400)
    try:
        validate_email(email)
    except DjangoValidationError:
        return JsonResponse({'ok': False, 'message': '邮箱格式不正确，请检查后重试。'}, status=400)

    if get_user_model().objects.filter(email__iexact=email).exists():
        return JsonResponse({'ok': False, 'message': '该邮箱已注册，可以直接登录。'}, status=400)

    left = cooldown_left(request)
    if left:
        return JsonResponse({
            'ok': False, 'message': '请 %d 秒后再获取验证码。' % left, 'cooldown': left,
        }, status=429)

    code = issue_email_code(request, email)
    if not send_email_code(email, code):
        clear_email_code(request)
        return JsonResponse({'ok': False, 'message': '验证码邮件发送失败，请稍后重试。'}, status=500)

    return JsonResponse({
        'ok': True,
        'message': '验证码已发送到 %s，%d 分钟内有效。' % (email, CODE_TTL // 60),
        'cooldown': COOLDOWN,
    })


# 兼容旧接口名
send_verification_code = send_register_code


def password_reset_view(request):
    """忘记密码页：邮箱验证码 + 新密码 + 字母+数字验证码。"""
    if request.method == 'POST':
        form = PasswordResetForm(request, request.POST)
        if form.is_valid():
            form.save()
            clear_email_code(request, prefix='reset')
            clear_code(request, RESET_SESSION_KEY)
            messages.success(request, '密码已重置，请用新密码登录。')
            return redirect('home:login')
        ensure_code(request, key=RESET_SESSION_KEY, force=True)
        messages.error(request, '重置失败，请按提示修改。')
    else:
        form = PasswordResetForm(request)
        ensure_code(request, key=RESET_SESSION_KEY)

    return render(request, 'accounts/password_reset.html', {'form': form, 'nav': ''})


password_reset_form = password_reset_view


@require_POST
def send_reset_code(request):
    """向已注册邮箱发送重置密码验证码（AJAX 调用）。"""
    email = (request.POST.get('email') or '').strip().lower()
    if not email.isascii() or not ASCII_EMAIL_RE.match(email):
        return JsonResponse({
            'ok': False,
            'message': '邮箱只能使用英文、数字和常见符号，请填写英文地址。',
        }, status=400)
    try:
        validate_email(email)
    except DjangoValidationError:
        return JsonResponse({'ok': False, 'message': '邮箱格式不正确，请检查后重试。'}, status=400)

    if not get_user_model().objects.filter(email__iexact=email).exists():
        return JsonResponse({'ok': False, 'message': '该邮箱还没有注册，请检查拼写。'}, status=400)

    left = cooldown_left(request, prefix='reset')
    if left:
        return JsonResponse({
            'ok': False, 'message': '请 %d 秒后再获取验证码。' % left, 'cooldown': left,
        }, status=429)

    code = issue_email_code(request, email, prefix='reset')
    if not send_email_code(email, code, purpose='reset'):
        clear_email_code(request, prefix='reset')
        return JsonResponse({'ok': False, 'message': '验证码邮件发送失败，请稍后重试。'}, status=500)

    return JsonResponse({
        'ok': True,
        'message': '验证码已发送到 %s，%d 分钟内有效。' % (email, CODE_TTL // 60),
        'cooldown': COOLDOWN,
    })


@require_POST
def logout_view(request):
    """退出登录（只接受 POST，防止被外部链接触发）。"""
    if is_site_authed(request):
        auth_logout(request)
        messages.success(request, '你已安全退出。')
    return redirect('home:index')


logout = logout_view


@login_required
def profile(request):
    """登录后的个人中心：资料 + 我的文章。"""
    return render(request, 'accounts/profile.html', {
        'my_articles': request.user.articles.all()[:10],
        'nav': '',
    })


@login_required
def password_change_view(request):
    """独立修改密码页：校验当前密码与新密码规则。"""
    if request.method == 'POST':
        form = PasswordChangeForm(request.user, data=request.POST)
        if form.is_valid():
            form.save()
            update_session_auth_hash(request, request.user)
            messages.success(request, '密码已修改，下次登录请使用新密码。')
            return redirect('home:profile')
        messages.error(request, '密码修改失败，请按提示检查。')
    else:
        form = PasswordChangeForm(request.user)

    return render(request, 'accounts/password_change.html', {
        'form': form,
        'nav': '',
    })


# ===================== 留言板（blog 规则：本人可见、蜜罐、防刷） =====================

def message_page(request):
    """留言页：GET 展示留言列表，POST 提交新留言。仅前台登录用户可留言。"""
    site_setting = SiteSetting.objects.first()
    user = site_user(request)
    form = {'content': ''}
    errors = {}
    form_error = ''

    if request.method == 'POST':
        form['content'] = (request.POST.get('content') or '').strip()

        # 蜜罐：website 输入框对人隐藏，只有机器人会填；填了就静默丢弃
        if (request.POST.get('website') or '').strip():
            return redirect('home:message')

        if user is None:
            messages.warning(request, '请先登录后再留言。')
            return redirect('%s?next=%s' % (reverse('home:login'), reverse('home:message')))

        now = int(time.time())
        last = request.session.get(MESSAGE_LAST_KEY)
        left = MESSAGE_MIN_INTERVAL - (now - last) if last else 0
        if left > 0:
            form_error = '留言得太快了，请 %d 秒后再试。' % left
        if not form['content']:
            errors['content'] = '留言内容不能为空。'
        elif len(form['content']) > MESSAGE_MAX_LENGTH:
            errors['content'] = '留言不能超过 %d 字。' % MESSAGE_MAX_LENGTH

        if not form_error and not errors:
            Message.objects.create(
                user=user, nickname=user.username[:100], email=user.email or '',
                content=form['content'],
            )
            request.session[MESSAGE_LAST_KEY] = now
            messages.success(request, '留言已提交，感谢你的来访！')
            return redirect('home:message')

    message_title = (site_setting.message_title if site_setting else '') or '留言'
    # 留言仅本人可见：登录用户只看到自己发的（含站长回复）；未登录一条都不展示。
    if user is not None:
        visible = Message.objects.filter(
            Q(user=user) | Q(user=None, nickname=user.username)
        )
    else:
        visible = Message.objects.none()
    context = {
        'nav': 'message',
        'message_title': message_title,
        'message_placeholder': (site_setting.message_placeholder if site_setting else ''),
        'page_obj': _paginate(request, visible, per_page=MESSAGE_PAGE_SIZE),
        'total': visible.count(),
        'form': form,
        'errors': errors,
        'form_error': form_error,
        'login_url': '%s?next=%s' % (reverse('home:login'), reverse('home:message')),
    }
    return render(request, 'home/message.html', context)


@require_POST
def submit_message(request):
    """留言提交 AJAX 接口（兼容旧前端）；校验规则与留言页一致。"""
    if not is_site_authed(request):
        return JsonResponse({'code': 1, 'msg': '请先登录后再留言'})

    nickname = request.POST.get('nickname', '').strip() or request.user.username
    email = request.POST.get('email', '').strip()
    website = request.POST.get('website', '').strip()
    content = request.POST.get('content', '').strip()

    if not content:
        return JsonResponse({'code': 1, 'msg': '留言内容不能为空。'})
    if len(content) > MESSAGE_MAX_LENGTH:
        return JsonResponse({'code': 1, 'msg': '留言不能超过 %d 字。' % MESSAGE_MAX_LENGTH})
    if email and '@' not in email:
        return JsonResponse({'code': 1, 'msg': '邮箱格式不正确'})

    Message.objects.create(user=request.user, nickname=nickname[:100], email=email,
                           website=website, content=content)
    return JsonResponse({'code': 0, 'msg': '留言成功，感谢您的留言！'})


# ===================== home_blog 自有：投稿 / 用户中心 =====================

def _content_to_html(text):
    """正文文本转 HTML：纯文本按行转段落，已带块级 HTML 的行原样保留。"""
    text = (text or '').replace("\r\n", "\n").strip()
    if not text:
        return ""
    out = []
    for line in text.split("\n"):
        s = line.strip()
        if not s:
            continue
        if re.fullmatch(r"<img\b[^>]*>", s, re.I):
            out.append(s)
            continue
        if re.search(r"<\s*(p|div|h[1-6]|ul|ol|li|br|table)\b", s, re.I):
            out.append(s)
            continue
        out.append("<p>%s</p>" % escape(s))
    return "".join(out)


def _html_to_text(html):
    """HTML 转回可编辑的纯文本（回填编辑框用）。"""
    html = re.sub(r"<br\s*/?>", "\n", html or "", flags=re.I)
    html = re.sub(r"(<img\b[^>]*>)", r"\n\1\n", html, flags=re.I)
    html = re.sub(r"</(p|div|li|h[1-6])>", "\n", html, flags=re.I)
    text = re.sub(r"<(?!img)[^>]+>", "", html, flags=re.I)
    lines = [unescape(x).strip() for x in text.split("\n")]
    return "\n".join([x for x in lines if x])


def _cover_error(cover):
    ext = os.path.splitext(cover.name or "")[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".avif", ".heic"):
        return "封面图只支持 jpg/png/gif/webp/bmp/svg/avif/heic 格式"
    return ""


def _clean_tags(raw):
    values = []
    for item in raw:
        values.extend(tag_names(item))
    out = []
    for t in values:
        if t not in out:
            out.append(t)
    return ','.join(out[:6])


def _category_or_none(raw):
    if str(raw).isdigit():
        return Category.objects.filter(id=int(raw)).first()
    return None


def _unique_slug(base):
    slug, n = base, 2
    while Article.objects.filter(slug=slug).exists():
        slug = f'{base}-{n}'
        n += 1
    return slug


def tag_cloud():
    counts = {}
    for tags in Article.objects.exclude(tags='').values_list('tags', flat=True):
        for t in tag_names(tags):
            counts[t] = counts.get(t, 0) + 1
    return [{'name': t, 'count': c, 'url': f'/search/?q={t}'}
            for t, c in sorted(counts.items(), key=lambda x: (-x[1], x[0]))]


def user_center(request):
    """用户中心：我的文章列表 + 投稿表单。"""
    if not request.user.is_authenticated:
        return HttpResponseRedirect('/login')

    articles = Article.objects.filter(author=request.user).select_related('category')
    return render(request, "user/user_center.html", {
        "articles": articles,
        "article_count": articles.count(),
        "total_views": articles.aggregate(total=Sum('views'))['total'] or 0,
        "tags": tag_cloud(),
        "categories": Category.objects.all(),
        "nav": '',
    })


def submit_article(request):
    """文章发布（封面图、标签为必选；作者 = 当前登录账号）。"""
    if not request.user.is_authenticated:
        return JsonResponse({"code": 1, "msg": "请先登录"})

    title = (request.POST.get("title") or "").strip()
    if not title:
        return JsonResponse({"code": 1, "msg": "标题不能为空"})
    cover = request.FILES.get("cover")
    if not cover:
        return JsonResponse({"code": 1, "msg": "请选择一张封面图"})
    cover_msg = _cover_error(cover)
    if cover_msg:
        return JsonResponse({"code": 1, "msg": cover_msg})
    tags = _clean_tags(request.POST.getlist("tags"))
    if not tags:
        return JsonResponse({"code": 1, "msg": "请选择一个标签"})
    if len(tags) > 120:
        return JsonResponse({"code": 1, "msg": "标签过多"})

    article = Article.objects.create(
        title=title,
        slug=_unique_slug(slugify(title, allow_unicode=True) or 'post'),
        category=_category_or_none(request.POST.get("category")),
        summary=(request.POST.get("summary") or "").strip(),
        content=_content_to_html(request.POST.get("content") or ""),
        tags=tags,
        author=request.user,
        cover_image=cover,
    )
    return JsonResponse({"code": 0, "msg": "添加成功!", "a_id": article.id, "cover": article.cover_url})


def update_article(request):
    """修改已发布文章：标题 / 摘要 / 正文 / 封面 / 标签 / 栏目。"""
    if not request.user.is_authenticated:
        return JsonResponse({"code": 1, "msg": "请先登录"})

    a_id = request.POST.get("a_id")
    if not a_id or not str(a_id).isdigit():
        return JsonResponse({"code": 1, "msg": "缺少文章 id"})
    article = get_object_or_404(Article, id=int(a_id))
    if article.author_id != request.user.id:
        return JsonResponse({"code": 1, "msg": "只能修改自己的文章"})

    title = (request.POST.get("title") or "").strip()
    if not title:
        return JsonResponse({"code": 1, "msg": "标题不能为空"})
    tags = _clean_tags(request.POST.getlist("tags"))
    if not tags:
        return JsonResponse({"code": 1, "msg": "请选择一个标签"})
    cover = request.FILES.get("cover")
    if cover:
        cover_msg = _cover_error(cover)
        if cover_msg:
            return JsonResponse({"code": 1, "msg": cover_msg})
    elif not article.cover_image and not article.cover:
        return JsonResponse({"code": 1, "msg": "这篇文章还没有封面图，请选择一张"})

    article.title = title
    article.summary = (request.POST.get("summary") or "").strip()
    article.content = _content_to_html(request.POST.get("content") or "")
    article.tags = tags
    if request.POST.get("category"):
        article.category = _category_or_none(request.POST.get("category"))
    if cover:
        article.cover_image = cover
    article.save()

    return JsonResponse({"code": 0, "msg": "修改已保存", "a_id": article.id, "cover": article.cover_url})


def article_data(request, a_id):
    """供用户中心编辑文章时回填表单。"""
    if not request.user.is_authenticated:
        return JsonResponse({"code": 1, "msg": "请先登录"})
    article = get_object_or_404(Article, id=a_id)
    if article.author_id != request.user.id:
        return JsonResponse({"code": 1, "msg": "只能查看自己的文章"})
    return JsonResponse({
        "code": 0,
        "id": article.id,
        "title": article.title,
        "summary": article.summary,
        "content": _html_to_text(article.content),
        "cover": article.cover_url,
        "tags": article.tag_list,
        "category": article.category_id or "",
    })


def upload_editor_image(request):
    """正文插图上传：返回可直接插入正文的图片地址。"""
    if not request.user.is_authenticated:
        return JsonResponse({"code": 1, "msg": "请先登录"})
    f = request.FILES.get("image")
    if not f:
        return JsonResponse({"code": 1, "msg": "没有收到图片文件"})
    ext = os.path.splitext(f.name)[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".avif", ".heic"):
        return JsonResponse({"code": 1, "msg": "只支持 jpg/png/gif/webp/bmp/svg/avif/heic 格式"})

    folder = os.path.join(settings.MEDIA_ROOT, "editor")
    os.makedirs(folder, exist_ok=True)
    filename = uuid4().hex + ext
    with open(os.path.join(folder, filename), "wb+") as dst:
        for chunk in f.chunks():
            dst.write(chunk)

    url = settings.MEDIA_URL + "editor/" + filename
    return JsonResponse({"code": 0, "msg": "上传成功", "url": url})


# ===================== home_blog 自有：商城 / 旅拍 / 视频 =====================

def shop(request):
    """商城页：展示后台维护的商品（图片、名称、介绍、价格）。"""
    products = Product.objects.all()
    return render(request, 'user/shop.html', {
        'products': products,
        'nav': '',
    })


def product_detail(request, p_id):
    """商品详情页：大图、名称、价格、完整产品介绍。"""
    product = get_object_or_404(Product, id=p_id)
    detail_images = product.detail_images.all().order_by('sort_order', 'id')
    return render(request, 'user/product_detail.html', {
        'product': product,
        'detail_images': detail_images,
        'nav': '',
    })


def travels(request, a_id):
    """旅拍详情页（浏览量 +1）。"""
    travel = get_object_or_404(Travel, id=a_id)
    travel.views += 1
    travel.save()
    return render(request, 'user/travel.html', {'travel': travel, 'nav': ''})


def travel_list(request):
    """旅拍列表页。"""
    travels = Travel.objects.all()
    return render(request, 'user/travel_image.html', {'travel': travels, 'nav': ''})


def image_list(request, a_id):
    images = get_object_or_404(Photo, id=a_id)
    return render(request, 'user/image.html', {'image': images, 'nav': ''})


def videos(request, a_id):
    video = get_object_or_404(Video, id=a_id)
    return render(request, 'video/video.html', {'video': video, 'nav': ''})


def tag_page(request, name):
    """旧标签入口：跳搜索结果按标签归类。"""
    return HttpResponseRedirect(f'/search/?q={name}')
