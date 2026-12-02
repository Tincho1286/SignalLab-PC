"""Contextual model destinations join the standard reuse menu."""
from PySide6.QtCore import QObject,QEvent
from PySide6.QtWidgets import QAbstractButton


def populate_destinations(menu, items, send, *, preferred=()):
    """Expose the calculations that accept this result in both reuse surfaces."""
    from .tool_catalog import AREA_BY_ID, ENTRIES, detail_for, normalized_key
    from .workflow_choices import public_variants, variant_title

    available = {normalized_key(item): item for item in items}
    menus, actions, groups = [], [], {}

    def add(parent, route, label):
        action = parent.addAction(label, lambda checked=False, target=route: send(target))
        action.setToolTip(detail_for(route)['summary'])
        actions.append(action)

    for key in preferred:
        if key in available:
            route = available.pop(key)
            add(menu, route, detail_for(route)['title'])
    if actions and available:
        menu.addSeparator()
    for entry in ENTRIES:
        variants = [(key, available[key]) for key, _ in public_variants(entry) if key in available]
        if not variants:
            continue
        area = entry['area']
        if area not in groups:
            groups[area] = menu.addMenu(AREA_BY_ID[area][1])
            menus.append(groups[area])
        parent = groups[area]
        if len(variants) > 1:
            parent = parent.addMenu(entry['title'])
            menus.append(parent)
        for key, route in variants:
            label = variant_title(entry, key) if len(variants) > 1 else detail_for(route)['title']
            add(parent, route, entry.get('destination_labels', {}).get(key, label))
    return menus, actions


class ContextReuse(QObject):
    def __init__(self,surface):super().__init__(surface);self.surface=surface;self.sources=[];self.connected=set()
    def eventFilter(self,watched,event):
        if event.type() in (QEvent.Type.Show,QEvent.Type.ShowToParent):watched.hide()
        return False
    def install(self,dock):
        for button in self.surface.content.findChildren(QAbstractButton):
            if button.property('resultReuseMenu') and button not in self.sources:self.sources.append(button);button.setProperty('resultReuseCaptured',True);button.installEventFilter(self);button.hide()
        for bar,_,_ in dock.entries:
            button=bar.slots.get('reuse');menu=button.menu() if button is not None else None
            if menu is not None and bar.property('systemResultActions') and menu not in self.connected:
                self.connected.add(menu);menu.aboutToShow.connect(lambda target=menu:self.append(target))
    def append(self,menu):
        exports=self.surface.result_exports
        for button in self.sources:
            if button.menu() is not None and exports.path(button.parentWidget()) is not None:
                menu.addSeparator();action=menu.addMenu(button.menu());action.setText(button.property('resultReuseMenu'));action.setEnabled(button.isEnabled());action.setToolTip(button.toolTip())


def install(surface,dock):
    commands=getattr(surface,'context_reuse',None)
    if commands is None:commands=ContextReuse(surface);surface.context_reuse=commands
    commands.install(dock)
