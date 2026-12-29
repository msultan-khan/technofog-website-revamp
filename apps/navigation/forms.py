from django import forms
from django.forms import inlineformset_factory

from apps.categories.models import Category
from apps.cms.models import ContentItem
from apps.core.forms import StyledModelForm

from .models import NavigationItem, NavigationMenu


class NavigationMenuForm(StyledModelForm):
    class Meta:
        model = NavigationMenu
        fields = ["name", "location", "is_active"]


class NavigationItemForm(StyledModelForm):
    class Meta:
        model = NavigationItem
        fields = ["label", "description", "mega_feature_title", "mega_feature_text", "mega_feature_button_label", "mega_feature_button_url",
                  "link_type", "page", "content_type", "category", "item", "url", "parent", "position", "auto_children",
                  "is_visible", "open_in_new_tab", "icon", "is_button"]
        widgets = {"position": forms.NumberInput(attrs={"style": "max-width:90px"})}

    def __init__(self, *args, menu=None, **kwargs):
        super().__init__(*args, **kwargs)
        menu = menu or (self.instance.menu if self.instance.pk else None)
        parents = NavigationItem.objects.filter(menu=menu, parent__isnull=True) if menu and menu.pk else NavigationItem.objects.none()
        if self.instance.pk:
            parents = parents.exclude(pk=self.instance.pk)
        self.fields["parent"].queryset = parents
        self.fields["category"].queryset = Category.objects.select_related("content_type").order_by("content_type__position", "path")
        self.fields["category"].label_from_instance = lambda c: f"{c.content_type.plural_name}: {c}"
        self.fields["item"].queryset = ContentItem.objects.filter(status="published").select_related("content_type").order_by("content_type__position", "title")
        self.fields["item"].label_from_instance = lambda i: f"{i.content_type.singular_name}: {i.title}"
        for f in ("page", "content_type", "category", "item", "parent"):
            self.fields[f].required = False
        self.fields["label"].label = "Heading (label)"
        self.fields["label"].help_text = "Text shown in the header or mega menu. Leave empty to use the linked item/category name."
        self.fields["description"].label = "Mega menu description"
        self.fields["description"].help_text = "Child items: the short text shown under this heading in the mega menu."
        self.fields["mega_feature_title"].label = "Promo card heading (right column)"
        self.fields["mega_feature_title"].help_text = "Top-level item only. Heading for the colored card in the mega menu's right column."
        self.fields["mega_feature_text"].label = "Promo card text"
        self.fields["mega_feature_text"].help_text = "Top-level item only. Short text inside the promo card."
        self.fields["mega_feature_button_label"].label = "Promo card button text"
        self.fields["mega_feature_button_url"].label = "Promo card button link"
        self.fields["parent"].help_text = "Leave empty for a top-level header item. Choose a top-level item to place this item inside its mega menu."


class _ItemFormSetBase(forms.BaseInlineFormSet):
    def get_form_kwargs(self, index):
        kwargs = super().get_form_kwargs(index)
        kwargs["menu"] = self.instance
        return kwargs


NavigationItemFormSet = inlineformset_factory(NavigationMenu, NavigationItem, form=NavigationItemForm, formset=_ItemFormSetBase,
                                              extra=1, can_delete=True)
