from django.utils.translation import gettext_lazy as _

from netbox.plugins import PluginMenuButton, PluginMenuItem

# Listed under Plugins in the navigation bar.
menu_items = (
    PluginMenuItem(
        link='plugins:netbox_labels:labeltemplate_list',
        link_text=_('Label Templates'),
        permissions=['netbox_labels.view_labeltemplate'],
        buttons=(
            PluginMenuButton(
                link='plugins:netbox_labels:labeltemplate_add',
                title=_('Add'),
                icon_class='mdi mdi-plus-thick',
                permissions=['netbox_labels.add_labeltemplate'],
            ),
        ),
    ),
    PluginMenuItem(
        link='plugins:netbox_labels:labellogo_list',
        link_text=_('Label Logos'),
        permissions=['netbox_labels.view_labellogo'],
        buttons=(
            PluginMenuButton(
                link='plugins:netbox_labels:labellogo_add',
                title=_('Add'),
                icon_class='mdi mdi-plus-thick',
                permissions=['netbox_labels.add_labellogo'],
            ),
        ),
    ),
)
