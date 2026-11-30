from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.urls import reverse

from apps.cms.models import ContentTypeDefinition
from apps.dashboard.generic import Col, DashCreateView, DashDeleteView, DashListView, DashUpdateView

from .forms import CategoryForm, TagForm
from .models import Category, Tag


class TypeScoped:
    def dispatch(self, request, *args, **kwargs):
        self.ctype = get_object_or_404(ContentTypeDefinition, slug=kwargs["type_slug"])
        return super().dispatch(request, *args, **kwargs)

    def list_kwargs(self, *args):
        return {"type_slug": self.ctype.slug}


class CategoryIndex(DashListView):
    """Landing: pick a content type to manage its categories."""

    model = ContentTypeDefinition
    required_permissions = ("categories.view_category",)
    title = "Categories"
    subtitle = "Choose a content type to manage its category tree."
    columns = [Col("Content type", "plural_name", link=True), Col("Categories", "n", css="text-center"), Col("Subcategories allowed", lambda o: "Yes" if o.supports_subcategories else "No")]
    paginate_by = 50

    def base_queryset(self):
        return ContentTypeDefinition.objects.filter(supports_categories=True).annotate(n=Count("categories"))

    def edit_url(self, obj):
        return reverse("categories:list", args=[obj.slug])


class CategoryList(TypeScoped, DashListView):
    model = Category
    required_permissions = ("categories.view_category",)
    template_name = "dashboard/categories/list.html"
    paginate_by = 200
    search_fields = ("name", "slug")

    def base_queryset(self):
        return (Category.objects.filter(content_type=self.ctype).select_related("parent")
                .annotate(n=Count("items", distinct=True)).order_by("path"))

    def get_context_data(self, **kwargs):
        self.title = f"{self.ctype.plural_name} categories"
        ctx = super().get_context_data(**kwargs)
        ctx.update(ctype=self.ctype,
                   create_url=reverse("categories:create", args=[self.ctype.slug]) if self.request.user.has_perm("categories.add_category") else "",
                   breadcrumbs=[("Dashboard", reverse("dashboard:home")), ("Categories", reverse("categories:index")), (self.ctype.plural_name, None)])
        return ctx


class CategoryFormMixin(TypeScoped):
    model = Category
    form_class = CategoryForm
    list_url_name = "categories:list"
    list_label = "Categories"
    success_message = "Category saved."

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["content_type"] = self.ctype
        if self.request.method == "GET" and self.request.GET.get("parent"):
            kwargs.setdefault("initial", {})["parent"] = self.request.GET["parent"]
        return kwargs

    def get_queryset(self):
        return Category.objects.filter(content_type=self.ctype)


class CategoryCreate(CategoryFormMixin, DashCreateView):
    required_permissions = ("categories.add_category",)
    title = "New category"


class CategoryUpdate(CategoryFormMixin, DashUpdateView):
    required_permissions = ("categories.change_category",)


class CategoryDelete(DashDeleteView):
    model = Category
    required_permissions = ("categories.delete_category",)
    list_url_name = "categories:list"

    def list_kwargs(self, obj):
        return {"type_slug": obj.content_type.slug}


class TagList(DashListView):
    model = Tag
    required_permissions = ("categories.view_tag",)
    title = "Tags"
    search_fields = ("name",)
    create_url_name = "categories:tag_create"
    create_permission = "categories.add_tag"
    edit_url_name = "categories:tag_edit"
    delete_url_name = "categories:tag_delete"
    delete_permission = "categories.delete_tag"
    columns = [Col("Tag", "name", link=True), Col("Slug", "slug"), Col("Records", "n", css="text-center")]

    def base_queryset(self):
        return Tag.objects.annotate(n=Count("items"))


class TagCreate(DashCreateView):
    model = Tag
    form_class = TagForm
    required_permissions = ("categories.add_tag",)
    list_url_name = "categories:tags"
    list_label = "Tags"
    title = "New tag"


class TagUpdate(DashUpdateView):
    model = Tag
    form_class = TagForm
    required_permissions = ("categories.change_tag",)
    list_url_name = "categories:tags"
    list_label = "Tags"


class TagDelete(DashDeleteView):
    model = Tag
    required_permissions = ("categories.delete_tag",)
    list_url_name = "categories:tags"
