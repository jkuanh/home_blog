import secrets

from django.conf import settings
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.core.mail import send_mail
from django.utils.html import format_html

from .models import (
    Article, AuthorProfile, CarouselImage, CarouselSlide, Category, FooterLink,
    Message, NavMenu, Photo, Product, ProductImage, SiteSetting, Travel, Video,
)

User = get_user_model()

# 随机密码字符集：去掉容易看错的 0/O、1/l，仍同时含字母和数字
PASSWORD_ALPHABET = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789'


def _generate_random_password(length=12):
    return ''.join(secrets.choice(PASSWORD_ALPHABET) for _ in range(length))


# Django 默认已注册用户模型；先卸载再换成站点自己的用户列表配置。
# 密码只保存哈希，后台任何位置都不显示、也无法还原明文。
admin.site.unregister(User)


@admin.register(User)
class BlogUserAdmin(BaseUserAdmin):
    """注册用户列表：只展示账号、邮箱、状态和时间，不展示密码明文。"""

    list_display = ('username', 'email', 'is_staff', 'is_active', 'date_joined', 'last_login')
    list_filter = ('is_staff', 'is_active', 'date_joined')
    search_fields = ('username', 'email')
    ordering = ('-date_joined',)
    actions = ('reset_random_password',)

    @admin.action(description='重置为随机密码并邮件通知用户')
    def reset_random_password(self, request, queryset):
        """给选中的用户生成 12 位随机密码，邮件发送；不把明文回显到后台。"""
        sent, skipped = [], []

        for user in queryset:
            if not user.email:
                skipped.append('%s（无邮箱）' % user.username)
                continue

            raw_password = _generate_random_password()
            user.set_password(raw_password)
            user.save(update_fields=['password'])

            subject = '【朱朱博客】密码已重置'
            body = (
                '你好，%s：\n\n'
                '管理员已为你重置博客密码。你的新随机密码是：\n\n'
                '    %s\n\n'
                '请尽快登录并在个人中心修改为自己记得住的密码。\n'
                '如果这不是你本人操作，请联系站点管理员。\n\n'
                '—— 朱朱博客'
            ) % (user.username, raw_password)

            try:
                send_mail(
                    subject, body, settings.DEFAULT_FROM_EMAIL, [user.email],
                    fail_silently=False,
                )
                sent.append(user.username)
            except Exception:
                skipped.append('%s（邮件发送失败）' % user.username)

        if sent:
            self.message_user(
                request,
                '已为 %d 位用户重置随机密码并发送邮件：%s' % (len(sent), '、'.join(sent)),
                level=messages.SUCCESS,
            )
        if skipped:
            self.message_user(
                request,
                '以下用户未处理：%s' % '、'.join(skipped),
                level=messages.WARNING,
            )


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'order', 'article_total')
    prepopulated_fields = {'slug': ('name',)}
    ordering = ('order',)
    search_fields = ('name', 'slug')

    @admin.display(description='文章数')
    def article_total(self, obj):
        return obj.articles.count()


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ('thumb', 'title', 'category', 'author', 'views', 'is_featured', 'created_at')
    list_filter = ('category', 'is_featured', 'created_at')
    search_fields = ('title', 'summary', 'content', 'tags')
    list_editable = ('is_featured',)
    prepopulated_fields = {'slug': ('title',)}
    readonly_fields = ('views', 'created_at', 'updated_at')
    fieldsets = (
        ('基础信息', {'fields': ('title', 'slug', 'category', 'author', 'tags')}),
        ('展示内容', {'fields': ('summary', 'cover_image', 'cover', 'content', 'is_featured')}),
        ('数据', {'fields': ('views', 'created_at', 'updated_at')}),
    )

    def save_model(self, request, obj, form, change):
        # 新建文章且未指定作者时，默认为当前后台账号
        if not change and obj.author_id is None and request.user.is_authenticated:
            obj.author = request.user
        super().save_model(request, obj, form, change)

    @admin.display(description='封面')
    def thumb(self, obj):
        if not obj.cover_url:
            return '—'
        return format_html(
            '<img src="{}" style="height:44px;width:66px;object-fit:cover;border-radius:4px">',
            obj.cover_url,
        )


@admin.register(Photo)
class PhotoAdmin(admin.ModelAdmin):
    list_display = ('thumb', 'title', 'category', 'order', 'created_at')
    list_filter = ('category',)
    search_fields = ('title', 'description')
    ordering = ('order', '-created_at')

    @admin.display(description='预览')
    def thumb(self, obj):
        if not obj.image_url:
            return '—'
        return format_html(
            '<img src="{}" style="height:44px;width:66px;object-fit:cover;border-radius:4px">',
            obj.image_url,
        )


class CarouselImageInline(admin.TabularInline):
    model = CarouselImage
    extra = 3
    fields = ('image', 'caption_title', 'order')
    verbose_name = '轮播图片'
    verbose_name_plural = '轮播图片'


@admin.register(CarouselSlide)
class CarouselSlideAdmin(admin.ModelAdmin):
    list_display = ('thumb', 'title', 'image_count', 'order', 'is_active', 'created_at')
    list_editable = ('order', 'is_active')
    list_filter = ('is_active', 'created_at')
    search_fields = ('title', 'images__caption_title')
    inlines = [CarouselImageInline]
    fieldsets = (
        ('单元信息', {'fields': ('title',)}),
        ('发布设置', {'fields': ('order', 'is_active')}),
    )

    @admin.display(description='图片数')
    def image_count(self, obj):
        return obj.image_count

    @admin.display(description='预览')
    def thumb(self, obj):
        if not obj.image_url:
            return '—'
        return format_html(
            '<img src="{}" style="height:44px;width:88px;object-fit:cover;border-radius:4px">',
            obj.image_url,
        )


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    """留言板：访客提交的内容只读，站长在这里标记已读并填写回复。"""

    list_display = ('user', 'nickname', 'content_brief', 'is_read', 'has_reply', 'created_time')
    list_filter = ('is_read', 'created_time')
    list_select_related = ('user',)
    list_editable = ('is_read',)
    search_fields = ('nickname', 'email', 'content', 'reply', 'user__username')
    readonly_fields = ('user', 'nickname', 'email', 'website', 'content', 'created_time')
    fields = ('user', 'nickname', 'email', 'website', 'content', 'created_time', 'is_read', 'reply')
    actions = ('mark_unread',)

    @admin.display(description='留言内容')
    def content_brief(self, obj):
        return obj.content[:30]

    @admin.display(description='已回复', boolean=True)
    def has_reply(self, obj):
        return bool(obj.reply)

    @admin.action(description='标记为未读')
    def mark_unread(self, request, queryset):
        updated = queryset.update(is_read=False)
        self.message_user(request, '已将 %d 条留言标记为未读。' % updated, level=messages.SUCCESS)


@admin.register(SiteSetting)
class SiteSettingAdmin(admin.ModelAdmin):
    """站点文案配置：全站只保留一条记录，留言板标题 / 提示语在这里改。"""

    list_display = ('logo_text', 'logo_icon', 'message_title', 'icp_number')
    search_fields = ('logo_text',)

    def has_add_permission(self, request):
        return not SiteSetting.objects.exists()


# ===================== home_blog 自有模块 =====================

@admin.register(Travel)
class TravelAdmin(admin.ModelAdmin):
    list_display = ('title', 'views', 'publish_time')


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = ('title', 'uploaded_at')


@admin.register(AuthorProfile)
class AuthorProfileAdmin(admin.ModelAdmin):
    list_display = ('title', 'qrcode_text')
    fieldsets = (
        ('首页「写在前面」板块（前台左栏底部卡片）', {
            'fields': ('title', 'avatar', 'intro_lines', 'qrcode', 'qrcode_text'),
            'description': '板块标题、头像、简介内容（每行一条，前台逐条翻页）、二维码与说明文字，保存后首页即时生效。',
        }),
    )

    def has_add_permission(self, request):
        return not AuthorProfile.objects.exists()


@admin.register(NavMenu)
class NavMenuAdmin(admin.ModelAdmin):
    list_display = ('title', 'url', 'sort_order')
    list_editable = ('url', 'sort_order')
    ordering = ('sort_order', 'id')


@admin.register(FooterLink)
class FooterLinkAdmin(admin.ModelAdmin):
    list_display = ('title', 'url', 'sort_order')
    list_editable = ('url', 'sort_order')
    ordering = ('sort_order', 'id')


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ('image', 'sort_order')
    ordering = ('sort_order', 'id')


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('image_thumb', 'name', 'price', 'sort_order')
    list_display_links = ('name',)
    list_editable = ('price', 'sort_order')
    search_fields = ('name', 'intro')
    ordering = ('sort_order', 'id')
    inlines = [ProductImageInline]

    @admin.display(description='产品图片')
    def image_thumb(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="width:64px;height:64px;object-fit:cover;border-radius:6px;">',
                obj.image.url,
            )
        return '—'


# 全局
admin.site.site_header = '后台管理'
admin.site.site_title = '个人博客后台管理'
