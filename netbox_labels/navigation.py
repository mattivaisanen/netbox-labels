from django.utils.translation import gettext_lazy as _

from netbox.plugins import PluginMenu, PluginMenuButton, PluginMenuItem

# Its own tab in the navigation bar, like "Organization" or "IPAM".
menu = PluginMenu(
    label=_('Labels'),
    icon_class='mdi mdi-label-multiple-outline',
    groups=(
        (_('Labels'), (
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
                link='plugins:netbox_labels:bulk_print',
                link_text=_('Bulk Print'),
                # Without a template to print with, the page is of no use.
                permissions=['netbox_labels.view_labeltemplate'],
            ),
        )),
        (_('Setup'), (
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
            PluginMenuItem(
                link='plugins:netbox_labels:settings',
                link_text=_('Settings'),
                staff_only=True,  # superusers only
            ),
        )),
    ),
)
