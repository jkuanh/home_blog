from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
# from .views import (index, detail, travels, search, Images, image_list, traveled, videos,
#                     register, send_verification_code, login, user_center, logout, submit_article)
from .views import *


urlpatterns = [
    path('', index),
    path("detail/<int:a_id>", detail),
    path('wangeditor/', include('wangeditor.urls')),
    path('register', register),
    path('index', index),
    path("send_verification_code", send_verification_code),
    path("login", login),
    path('logout', logout),
    path("user_center", user_center),
    path("submit_article", submit_article),
    path('travel/<int:a_id>', travels),
    path('search/', search),
    path('upload_image/', Images),
    path('image_list/<int:a_id>', image_list),
    path('travel_image/', traveled),
    path('videos/<int:a_id>', videos),
    path('password_reset_form', password_reset_form),
    path('home/', home),
    path('culture/', culture),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
