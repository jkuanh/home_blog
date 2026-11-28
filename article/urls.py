from django.conf import settings
from django.conf.urls.static import static
from django.urls import path

from . import views

app_name = 'home'

urlpatterns = [
    # —— blog 共有页面 ——
    path('', views.index, name='index'),
    path('gallery/', views.gallery, name='gallery'),
    path('about/', views.about, name='about'),
    path('news/', views.news, name='news'),
    path('culture/', views.culture, name='culture'),
    path('message/', views.message_page, name='message'),
    path('category/<slug:slug>/', views.category, name='category'),
    path('article/<str:slug>/', views.article_detail, name='article'),
    path('search/', views.search, name='search'),

    # —— 认证 ——
    path('accounts/login/', views.login_view, name='login'),
    path('accounts/captcha/', views.captcha_image, {'kind': 'login'}, name='captcha'),
    path('accounts/captcha/register/', views.captcha_image, {'kind': 'register'},
         name='register_captcha'),
    path('accounts/captcha/reset/', views.captcha_image, {'kind': 'reset'},
         name='reset_captcha'),
    path('accounts/register/', views.register_view, name='register'),
    path('accounts/register/code/', views.send_register_code, name='register_code'),
    path('accounts/password-reset/', views.password_reset_view, name='password_reset'),
    path('accounts/password-reset/code/', views.send_reset_code, name='password_reset_code'),
    path('accounts/logout/', views.logout_view, name='logout'),
    path('accounts/profile/', views.profile, name='profile'),
    path('accounts/password-change/', views.password_change_view, name='password_change'),

    # —— home_blog 自有：投稿 / 用户中心 ——
    path('user_center', views.user_center, name='user_center'),
    path('submit_article/', views.submit_article, name='submit_article'),
    path('update_article/', views.update_article, name='update_article'),
    path('article_data/<int:a_id>/', views.article_data, name='article_data'),
    path('upload_editor_image/', views.upload_editor_image, name='upload_editor_image'),

    # —— home_blog 自有：商城 / 旅拍 / 视频 / 图库 ——
    path('shop/', views.shop, name='shop'),
    path('shop/<int:p_id>/', views.product_detail, name='product_detail'),
    path('travel/<int:a_id>/', views.travels, name='travel'),
    path('travel_image/', views.travel_list, name='travel_list'),
    path('videos/<int:a_id>/', views.videos, name='videos'),
    path('image_list/<int:a_id>/', views.image_list, name='image_list'),
    path('upload_image/', views.gallery, name='upload_image'),

    # —— 留言提交（AJAX 兼容旧前端） ——
    path('submit_message/', views.submit_message, name='submit_message'),

    # —— 旧路由别名（兼容既有链接与模型 get_absolute_url） ——
    path('detail/<int:a_id>/', views.detail, name='detail'),
    path('cat/<str:name>/', views.category_page, name='cat'),
    path('tag/<str:name>/', views.tag_page, name='tag'),
    path('register', views.register_view),
    path('login', views.login_view),
    path('logout', views.logout_view),
    path('password_reset_form', views.password_reset_view),
    path('send_verification_code', views.send_register_code),
]

# 开发环境由 Django 托管媒体文件；生产环境通常由 Nginx 直接托管
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
