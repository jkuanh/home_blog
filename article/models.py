"""数据模型：文章 / 栏目 / 图库 / 轮播 / 留言 结构与 blog 工程一致；
旅养、视频、商城、站点配置、个人简介为 home_blog 自有模块。"""
from django.conf import settings
from django.core.files.storage import default_storage
from django.core.validators import FileExtensionValidator
from django.db import models
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from wangeditor.fields import WangRichTextField

# 后台可上传的图片格式：都是浏览器能直接渲染的常见格式（含 SVG）
IMAGE_EXTENSIONS = ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'svg', 'avif', 'heic']
image_validator = FileExtensionValidator(
    IMAGE_EXTENSIONS,
    message='仅支持这些图片格式：' + ' / '.join(IMAGE_EXTENSIONS),
)


def resolve_image_url(value):
    """把封面 / 图库图片字段解析成能直接给 <img src> 用的地址。

    内置占位图（img/xxx.svg）走 STATIC_URL；后台上传的文件走 MEDIA_URL；
    带 http(s):// 或 / 开头的外链原样返回。模板和 JSON 接口共用这一套规则。
    """
    if not value:
        return ''
    name = str(getattr(value, 'name', value)).strip()
    if not name:
        return ''
    if name.startswith(('http://', 'https://', '//', '/')):
        return name
    if name.startswith('static/'):
        return static(name[len('static/'):])
    if name.startswith('img/'):
        return static(name)
    storage = getattr(value, 'storage', default_storage)
    try:
        return storage.url(name)
    except Exception:
        return static(name)


def tag_names(tags):
    """标签字符串（中英文逗号分隔）→ 去空去重的标签列表"""
    out = []
    for t in (tags or '').replace('，', ',').split(','):
        t = t.strip()
        if t and t not in out:
            out.append(t)
    return out


class Category(models.Model):
    """栏目：新闻 / 文化 / 影像 / 生活 …"""

    name = models.CharField('名称', max_length=20, unique=True)
    slug = models.SlugField('标识', max_length=30, unique=True, allow_unicode=True,
                            help_text='用于 URL，如 news / image')
    intro = models.CharField('栏目简介', max_length=120, blank=True)
    order = models.PositiveIntegerField('排序', default=0, help_text='数字越小越靠前')

    class Meta:
        db_table = 'tb_category'
        verbose_name = '栏目'
        verbose_name_plural = verbose_name
        ordering = ['order', 'id']

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse('home:category', args=[self.slug])


class Article(models.Model):
    """博客文章。"""

    title = models.CharField('标题', max_length=120)
    slug = models.SlugField('URL 标识', max_length=140, unique=True, allow_unicode=True, blank=True)
    category = models.ForeignKey(
        Category, verbose_name='所属栏目', null=True, blank=True,
        on_delete=models.PROTECT, related_name='articles',
    )
    summary = models.CharField('摘要', max_length=220, blank=True, help_text='列表页展示的一段话')
    content = models.TextField('正文', help_text='空行分段，详情页会自动拆成段落')
    # 封面两种来源：后台直接上传 cover_image（优先），或填静态占位图路径 cover
    cover_image = models.FileField(
        '封面图片', upload_to='covers/%Y/%m/', max_length=200, blank=True, null=True,
        validators=[image_validator],
        help_text='在后台直接上传图片；上传后前台优先用它。',
    )
    cover = models.CharField(
        '封面路径', max_length=200, default='img/cover-1.svg', blank=True,
        help_text='内置占位图路径，如 img/cover-1.svg；没上传封面图片时用这个。',
    )
    tags = models.CharField('标签', max_length=120, blank=True, help_text='多个标签用英文逗号分隔')
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='作者', null=True, blank=True,
        on_delete=models.SET_NULL, related_name='articles',
    )
    is_featured = models.BooleanField('首页推荐', default=False)
    views = models.PositiveIntegerField('阅读量', default=0)
    created_at = models.DateTimeField('发布时间', default=timezone.now)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        db_table = 'tb_article'
        verbose_name = '文章'
        verbose_name_plural = verbose_name
        ordering = ['-created_at']
        indexes = [models.Index(fields=['-created_at'])]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('home:article', args=[self.slug])

    @property
    def tag_list(self):
        return tag_names(self.tags)

    @property
    def cover_url(self):
        """前台 <img src> 可直接用的封面地址（上传图走 /media/，占位图走 /static/）。"""
        return resolve_image_url(self.cover_image or self.cover) or static('img/cover-1.svg')

    @property
    def author_name(self):
        u = self.author
        return (u.get_full_name() or u.username) if u else ''

    @property
    def read_minutes(self):
        """粗略估算阅读时长（按每分钟 400 字）。"""
        return max(1, round(len(self.content) / 400))


class Photo(models.Model):
    """图库照片。"""

    title = models.CharField('标题', max_length=60)
    image = models.FileField(
        '图片', upload_to='images/%Y/%m/', max_length=200,
        validators=[image_validator],
        help_text='支持 ' + ' / '.join(IMAGE_EXTENSIONS) + '；文件名尽量用英文，避免中文乱码。',
    )
    description = models.CharField('说明', max_length=120, blank=True)
    category = models.ForeignKey(
        Category, verbose_name='所属栏目', null=True, blank=True,
        on_delete=models.SET_NULL, related_name='photos',
    )
    order = models.PositiveIntegerField('排序', default=0)
    created_at = models.DateTimeField('收录时间', default=timezone.now, blank=True)

    class Meta:
        db_table = 'tb_image'
        verbose_name = '图库照片'
        verbose_name_plural = verbose_name
        ordering = ['order', '-created_at']

    def __str__(self):
        return self.title

    @property
    def image_url(self):
        """前台 <img src> 可直接用的图库地址。"""
        return resolve_image_url(self.image)


class CarouselSlide(models.Model):
    """首页轮播单元：一个单元内可上传多张图片，前端按顺序自动切换。"""

    title = models.CharField('单元标题', max_length=120)
    order = models.PositiveIntegerField('排序', default=0, help_text='数字越小越靠前')
    is_active = models.BooleanField('启用', default=True)
    created_at = models.DateTimeField('添加时间', default=timezone.now, blank=True)

    class Meta:
        verbose_name = '首页轮播单元'
        verbose_name_plural = verbose_name
        ordering = ['order', 'id']

    def __str__(self):
        return self.title


class CarouselImage(models.Model):
    """轮播单元内的单张图片；标题可留空继承所属单元。"""

    slide = models.ForeignKey(
        CarouselSlide, verbose_name='所属单元', on_delete=models.CASCADE,
        related_name='images',
    )
    image = models.FileField(
        '图片', upload_to='banners/%Y/%m/', max_length=200,
        validators=[image_validator],
        help_text='建议横版或方图；支持 ' + ' / '.join(IMAGE_EXTENSIONS) + '。',
    )
    caption_title = models.CharField('图片标题', max_length=120, blank=True)
    order = models.PositiveIntegerField('单元内排序', default=0, help_text='数字越小越靠前')
    created_at = models.DateTimeField('添加时间', default=timezone.now, blank=True)

    class Meta:
        verbose_name = '轮播图片'
        verbose_name_plural = verbose_name
        ordering = ['order', 'id']

    def __str__(self):
        return '%s 图片 #%s' % (self.slide.title, self.pk)

    @property
    def image_url(self):
        return resolve_image_url(self.image)

    @property
    def title(self):
        return self.caption_title or self.slide.title


class Message(models.Model):
    """留言板：仅留言者本人能在前台看到自己和站长的回复；后台可查看全部并回复"""
    # 发留言的前台账号；早期未登录时提交的留言没有归属，为空
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name='留言用户', null=True, blank=True,
        on_delete=models.SET_NULL, related_name='messages',
    )
    nickname = models.CharField(verbose_name='昵称/微信', max_length=100)
    email = models.EmailField(verbose_name='邮箱', blank=True, default='')
    website = models.CharField(verbose_name='网址', max_length=200, blank=True, default='')
    content = models.TextField(verbose_name='留言内容')
    reply = models.TextField(verbose_name='后台回复', blank=True, default='')
    created_time = models.DateTimeField(verbose_name='提交时间', auto_now_add=True)
    is_read = models.BooleanField(verbose_name='是否已读', default=False)

    class Meta:
        db_table = 'tb_message'
        verbose_name = '首页留言'
        verbose_name_plural = verbose_name
        ordering = ['-created_time']

    def __str__(self):
        return f'{self.nickname}：{self.content[:20]}'


# ===================== home_blog 自有模块 =====================

class Travel(models.Model):
    title = models.CharField(verbose_name='标题', max_length=200)
    image = models.ImageField(verbose_name='上传图片', upload_to='')
    description = WangRichTextField(verbose_name='简介')
    views = models.IntegerField(verbose_name='浏览量', default=0)
    publish_time = models.DateTimeField(verbose_name='上传时间', auto_now_add=True)

    class Meta:
        db_table = 'tb_travel'
        verbose_name = '旅养'
        verbose_name_plural = verbose_name


class Video(models.Model):
    title = models.CharField(verbose_name="标题", max_length=200)
    description = WangRichTextField(verbose_name="摘要", blank=True)
    video_file = models.FileField(verbose_name="上传视频", upload_to='videos/')
    uploaded_at = models.DateTimeField(verbose_name="上传时间", auto_now_add=True)

    class Meta:
        db_table = 'tb_video'
        verbose_name = '视频'
        verbose_name_plural = verbose_name


class AuthorProfile(models.Model):
    """个人简介：标题、四段简介、头像、联系二维码（仅保留一条记录）"""
    title = models.CharField(verbose_name='板块标题', max_length=100, default='个人简介')
    intro_lines = models.TextField(
        verbose_name='简介内容',
        help_text='每行一条简介，前台「写在前面」卡片逐条翻页显示'
    )
    avatar = models.ImageField(verbose_name='头像', upload_to='home/', blank=True, null=True)
    qrcode = models.ImageField(verbose_name='联系二维码', upload_to='home/', blank=True, null=True)
    qrcode_text = models.CharField(verbose_name='二维码下方文字', max_length=50, default='联系作者')

    class Meta:
        db_table = 'tb_author_profile'
        verbose_name = '个人简介'
        verbose_name_plural = verbose_name

    def __str__(self):
        return self.title


class SiteSetting(models.Model):
    """站点与首页文本配置（单例，后台仅保留一条记录）"""
    logo_icon = models.CharField(verbose_name='Logo缩写', max_length=20, default='ZXT')
    logo_text = models.CharField(verbose_name='站点名称', max_length=50, default='朱朱博客')
    travel_title_en = models.CharField(verbose_name='旅养板块英文标题', max_length=100, blank=True, default='')
    travel_title_cn = models.CharField(verbose_name='旅养板块中文标题', max_length=50, blank=True, default='')
    travel_btn_text = models.CharField(verbose_name='旅养按钮文字', max_length=50, default='分享更多')
    journal_title = models.CharField(verbose_name='旅行板块标题', max_length=100, default='Journal-旅行')
    journal_card_title = models.CharField(verbose_name='感想卡片标题', max_length=100, default='努力成为一个幸福的人')
    journal_author = models.CharField(verbose_name='感想署名', max_length=50, default='朱朱:')
    icp_number = models.CharField(verbose_name='备案号', max_length=100, blank=True, default='')
    icp_url = models.CharField(verbose_name='备案链接', max_length=200, blank=True, default='https://beian.miit.gov.cn')
    message_title = models.CharField(verbose_name='留言栏标题', max_length=50, default='留言')
    message_placeholder = models.CharField(verbose_name='留言输入提示语', max_length=200, blank=True, default='')

    class Meta:
        db_table = 'tb_site_setting'
        verbose_name = '站点设置'
        verbose_name_plural = verbose_name

    def __str__(self):
        return '站点设置'


class NavMenu(models.Model):
    """顶部导航菜单项"""
    title = models.CharField(verbose_name='菜单名称', max_length=50)
    url = models.CharField(verbose_name='链接地址', max_length=200, default='#')
    sort_order = models.IntegerField(verbose_name='排序', default=0)

    class Meta:
        db_table = 'tb_nav_menu'
        verbose_name = '导航菜单'
        verbose_name_plural = verbose_name
        ordering = ['sort_order', 'id']

    def __str__(self):
        return self.title


class FooterLink(models.Model):
    """首页底部栏链接：网上商城 / 生活馆 / 人生归属 / 外部博客等"""
    title = models.CharField(verbose_name='链接名称', max_length=50)
    url = models.CharField(verbose_name='链接地址', max_length=200, default='#')
    sort_order = models.IntegerField(verbose_name='排序', default=0)

    class Meta:
        db_table = 'tb_footer_link'
        verbose_name = '底部链接'
        verbose_name_plural = verbose_name
        ordering = ['sort_order', 'id']

    def __str__(self):
        return self.title


class Product(models.Model):
    """商城商品：产品名称、产品介绍、产品图片、价格"""
    name = models.CharField(verbose_name='产品名称', max_length=100)
    intro = models.TextField(verbose_name='产品介绍', blank=True, default='')
    image = models.ImageField(verbose_name='产品图片', upload_to='product/', blank=True, null=True)
    price = models.DecimalField(verbose_name='价格', max_digits=10, decimal_places=2, default=0)
    sort_order = models.IntegerField(verbose_name='排序', default=0)

    class Meta:
        db_table = 'tb_product'
        verbose_name = '商城商品'
        verbose_name_plural = verbose_name
        ordering = ['sort_order', 'id']

    def __str__(self):
        return self.name


class ProductImage(models.Model):
    """商品详情图：一个商品可上传任意多张，前台详情页以小图 + 放大镜展示"""
    product = models.ForeignKey(Product, verbose_name='所属商品', on_delete=models.CASCADE, related_name='detail_images')
    image = models.ImageField(verbose_name='详情图片', upload_to='product/detail/')
    sort_order = models.IntegerField(verbose_name='排序', default=0)

    class Meta:
        db_table = 'tb_product_image'
        verbose_name = '商品详情图'
        verbose_name_plural = verbose_name
        ordering = ['sort_order', 'id']

    def __str__(self):
        return f'{self.product.name} - 图{self.sort_order}'
