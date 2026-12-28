from collections import Counter
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.translation import gettext as _, ngettext
from django.views.decorators.http import require_GET
from django.views.generic import TemplateView
from django_sendfile import sendfile

from content.views.upload import others_drafts

from . import accounts, blocks, housekeeping


class DashboardView(TemplateView):
  """/ - the dashboard: where you land. For everyone: what happened on this
  day (or the coming week), what's recently added, the conversation, one
  item from the archive, the archive in numbers, and your own record. For
  someone who edits also their work - the inbox (with a dropzone), open
  notes - and the loose ends. Each block only what this viewer may see
  (dashboard/blocks.py). Signed out: a welcome, sign in and request an
  account - and, when part of the archive is public, what is: how many
  people and items, the newest as cards (blocks.open_to_everyone)."""
  template_name = 'dashboard/dashboard.html'

  def get(self, request, *args, **kwargs):
    # "Another" from the archive (cmnsd.js list.js): only that block, as JSON.
    if request.user.is_authenticated and request.headers.get('x-requested-with') == 'XMLHttpRequest':
      from django.template.loader import render_to_string
      from cmnsd.views.api.response import api_response
      html = render_to_string('dashboard/_random.html', {'random_item': blocks.from_the_archive(request)}, request=request)
      return api_response(request, html=html)
    return super().get(request, *args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super().get_context_data(**kwargs)
    request = self.request
    if not request.user.is_authenticated:
      # Signed out: a welcome and a way in, nothing else.
      from django.conf import settings
      context['approval'] = getattr(settings, 'CMNSD_REGISTRATION_REQUIRES_APPROVAL', False)
      context['open'] = blocks.open_to_everyone(request)
      return context
    today, coming_week = blocks.on_this_day(request)
    context.update({
      'today_events': today,
      'week_events': coming_week,
      'recent': blocks.recently_added(request),
      'favorites': blocks.family_favorites(request),
      'comments': blocks.conversation(request),
      'random_item': blocks.from_the_archive(request),
      'numbers': blocks.numbers(request),
      'work': blocks.your_work(request),
      'loose_ends': blocks.loose_end_groups(blocks.loose_ends(request)),
      'you': blocks.you(request),
      # Staff: other people's drafts waiting, counted on the inbox block.
      'others_drafts': sum(group['count'] for group in others_drafts(request)),
      'accounts': (
        {'waiting': list(accounts.waiting()[:5]), 'active': accounts.activity()[:5]}
        if accounts.may_manage_accounts(request.user) else None
      ),
    })
    return context



class GrowthView(LoginRequiredMixin, TemplateView):
  """dashboard/growth/ - the archive over the years (#484, dashboard/
  growth.py): items, people, events and transcripts as this viewer may
  see them, in total and added per period. ?from=&to= (a month 2023-12 or
  a day 2023-12-04) zooms in; each period's bar is a link to it. ?by=kind:
  the items by kind, ?by=events the events. ?by=date: not when things were added but the years
  they're about - items and events per decade (growth.by_date), its own
  chart and table, no periods. For everyone signed in."""
  template_name = 'dashboard/growth.html'
  square = False

  def get_context_data(self, **kwargs):
    from . import growth
    context = super().get_context_data(**kwargs)
    get = self.request.GET
    start, end = growth.parse_bound(get.get('from')), growth.parse_bound(get.get('to'), end=True)
    by = get.get('by') if get.get('by') in (growth.KIND, growth.EVENTS, growth.DATE) else None
    context['views'] = [
      {'label': _("the archive"), 'url': '?', 'active': by is None},
      {'label': _("items by kind"), 'url': '?by=kind', 'active': by == growth.KIND},
      {'label': _("events by kind"), 'url': '?by=events', 'active': by == growth.EVENTS},
      {'label': _("by date"), 'url': '?by=date', 'active': by == growth.DATE},
    ]
    context['by'] = by
    if by == growth.DATE:
      dated = growth.by_date(self.request)
      panel = get.get('panel') if get.get('panel') in growth.DATE_PANELS else None
      layout = (growth.DATE_SINGLE if panel else growth.DATE_SQUARE) if self.square else growth.DATE_WIDE
      image = reverse('dashboard:growth_image') + '?by=date'
      context.update({
        'dated': dated, 'data': dated,
        'decade_chart': growth.decade_chart(dated, layout, only=panel if self.square else None) if dated else None,
        'image_url': image,
        # Each panel as an image of its own, too.
        'panel_images': [
          {'label': label, 'url': f'{image}&panel={key}', 'name': f'date-{key}'}
          for key, label in zip(growth.DATE_PANELS, (_("items"), _("events"), _("family members alive")))
        ],
      })
      return context
    data = growth.growth(self.request, start, end, by=by)
    context['data'] = data
    if data is None:
      return context

    def address(**bounds):
      """?... for these bounds, in the view shown (by kind stays by kind)."""
      params = {**({'by': by} if by else {}), **{k: v for k, v in bounds.items() if v}}
      return '?' + urlencode(params) if params else '?'

    def zoom_url(period):
      if data['step'] == growth.MONTH:
        return address(**{'from': period.start.strftime('%Y-%m'), 'to': period.start.strftime('%Y-%m')})
      return address(**{'from': period.start.isoformat(), 'to': period.end.isoformat()})

    zoomed = bool(start or end)
    added_label = {growth.MONTH: _("added per month"), growth.WEEK: _("added per week"), growth.DAY: _("added per day")}[data['step']]
    panel = get.get('panel') if get.get('panel') in growth.PANELS else None
    image = reverse('dashboard:growth_image') + address(**{'from': get.get('from'), 'to': get.get('to')}).rstrip('?')
    context.update({
      'chart': growth.chart(data, None, growth.PANELS.get(panel, growth.SQUARE)) if self.square else growth.chart(data, zoom_url),
      'panel': panel,
      # The square image of this same view, to share (GrowthImageView) -
      # and each panel on its own.
      'image_url': image,
      'panel_images': [
        {'label': label, 'url': image + ('&' if '?' in image else '?') + f'panel={key}', 'name': f'{by or "archive"}-{key}'}
        for key, label in (('totals', _("in the archive")), ('added', added_label))
      ],
      'presets': [
        {'label': label, 'url': address(**{'from': f, 'to': t}),
         'active': (get.get('from', ''), get.get('to', '')) == (f, t)}
        for label, f, t in growth.presets(data['first'])
      ],
      'by': by,
      'zoomed': zoomed,
      'step': data['step'],
      'step_label': {growth.MONTH: _("by month"), growth.WEEK: _("by week"), growth.DAY: _("by day")}[data['step']],
      'added_label': added_label,
      'rows': [
        {'label': growth.period_label(p, data['step']), 'period': p, 'links': growth.added_links(p.start, p.end, by)}
        for p in data['periods']
      ],
      # Zoomed in: what was added in the whole period, each kind's list.
      'period_added': [
        {'series': s, 'count': sum(p.added[s.key] for p in data['periods']), 'url': links.get(s.key)}
        for links in [growth.added_links(data['start'], data['end'], by)] for s in data['series']
      ] if zoomed else None,
    })
    return context


class GrowthImageView(GrowthView):
  """dashboard/growth/image.svg - the chart as shown (same ?from=&to=&by=),
  square and light, with its title, period and the site: an image to
  share in a post. An SVG - the page turns it into a PNG in the browser
  (growth.html), so nothing to install on the server."""
  template_name = 'dashboard/growth_image.svg'
  content_type = 'image/svg+xml'
  square = True

  def get_template_names(self):
    # By date: its own chart, its own image.
    return ['dashboard/growth_date_image.svg' if self.request.GET.get('by') == 'date' else self.template_name]

  def get_context_data(self, **kwargs):
    from django.utils import timezone
    context = super().get_context_data(**kwargs)
    context.update({'site': self.request.get_host(), 'today': timezone.localdate()})
    return context


class LooseEndView(TemplateView):
  """dashboard/loose-ends/<name>/ - the items behind one loose end (people
  without a birth, photos without people, ...) - for someone who edits,
  each linking to where it's fixed, or "fine as it is" (a POST: dismissed
  from this loose end, dashboard.LooseEndDismissal). ?dismissed=1: the
  dismissed ones, with who, when and why, each to restore."""
  template_name = 'dashboard/loose_end.html'

  def get_context_data(self, **kwargs):
    context = super().get_context_data(**kwargs)
    name = kwargs['name']
    if name not in blocks.LOOSE_ENDS or not blocks.is_editor(self.request.user):
      raise Http404
    context.update({'name': name, 'label': blocks.LOOSE_ENDS[name]})
    if name == 'marked':
      context['marked'] = blocks.marked_loose_ends(self.request)
      context['items'] = [obj for objects in context['marked'].values() for obj in objects]
      return context
    from .progress import bar
    context['bar'] = bar(name, self.request)
    show_dismissed = self.request.GET.get('dismissed') == '1'
    items = blocks.loose_end_items(name, self.request, dismissed=show_dismissed)
    if items is None:
      raise Http404
    context['items'] = list(items.distinct()[:300])
    context['show_dismissed'] = show_dismissed
    context['dismissed_count'] = blocks.loose_end_items(name, self.request, dismissed=True).distinct().count()
    if show_dismissed:
      # Who, when and why, on each item.
      from django.contrib.contenttypes.models import ContentType
      from .models import LooseEndDismissal
      rows = LooseEndDismissal.objects.filter(
        name=name, content_type=ContentType.objects.get_for_model(items.model),
        object_id__in=[item.pk for item in context['items']],
      ).select_related('user')
      by_id = {row.object_id: row for row in rows}
      for item in context['items']:
        item.dismissal = by_id.get(item.pk)
      return context
    if name == 'people-without-role':
      # The people to give a role, on each item - one query, rows ready.
      from content.models import ContentPerson
      from people.models import Person
      from cmnsd.models.access import filter_accessible
      links = ContentPerson.objects.filter(
        content__in=context['items'], role='', person__in=filter_accessible(Person.objects.all(), self.request),
      ).select_related('person')
      people = Person._attach_portraits(Person._attach_lifespan([link.person for link in links]))
      by_item = {}
      for link, person in zip(links, people):
        person.content_role = ''
        by_item.setdefault(link.content_id, []).append(person)
      for item in context['items']:
        item.roleless_people = by_item.get(item.pk, [])
    if name in ('undated-events', 'undocumented-events'):
      # A pill per kind (?kind=, as /events/): a marriage is easier to find
      # proof for than a birth. Counts of the list itself.
      from events.views.EventListView import KINDS
      counts = Counter(dict(items.model.objects.filter(pk__in=items.values('pk')).values_list('kind').annotate(n=Count('pk')).values_list('kind', 'n')))
      kind = self.request.GET.get('kind', '')
      if kind not in counts:
        kind = ''
      context['kind'] = kind
      context['kinds'] = [('', _("all"), sum(counts.values()))] + [(value, label, counts[value]) for value, label in KINDS if counts[value]]
      if kind:
        items = items.filter(kind=kind)
        context['items'] = list(items.distinct()[:300])
      # Each person's together: what's undated or unproven in one life, side by side.
      context['items'] = blocks.events_by_person(items.distinct().filter(pk__in=[e.pk for e in context['items']]), self.request)
    if name == 'undocumented-events' and not show_dismissed:
      # Below the list: documented outside the archive - its description says where.
      cited = blocks.cited_events(self.request)
      context['cited'] = blocks.events_by_person(cited.filter(kind=kind) if kind else cited, self.request)
    return context


  def post(self, request, *args, **kwargs):
    """Dismiss an item from this loose end ("fine as it is", with an
    optional note) or restore it - only an item this loose end holds for
    this viewer (checked again here, not trusted from the form)."""
    from django.contrib.contenttypes.models import ContentType
    from .models import LooseEndDismissal
    name = kwargs['name']
    if not blocks.DISMISSABLE(name) or not blocks.is_editor(request.user):
      raise Http404
    restore = request.POST.get('action') == 'restore'
    items = blocks.loose_end_items(name, request, dismissed=restore)
    try:
      pk = int(request.POST.get('object_id', ''))
    except ValueError:
      raise Http404
    item = items.filter(pk=pk).first()
    if item is None:
      raise Http404
    content_type = ContentType.objects.get_for_model(items.model)
    if restore:
      LooseEndDismissal.objects.filter(name=name, content_type=content_type, object_id=pk).delete()
      messages.success(request, _("Back on the list."))
    else:
      LooseEndDismissal.objects.get_or_create(
        name=name, content_type=content_type, object_id=pk,
        defaults={'user': request.user, 'note': request.POST.get('note', '').strip()[:255]},
      )
      messages.success(request, _("Off the list - fine as it is."))
    url = reverse('dashboard:loose_end', args=[name])
    # Back to the kind it was dismissed from (?kind=, events).
    kind = request.GET.get('kind', '')
    if restore:
      return redirect(f'{url}?dismissed=1')
    return redirect(f'{url}?{urlencode({"kind": kind})}' if kind else url)


class HousekeepingView(TemplateView):
  """dashboard/housekeeping/ - the archive's storage, checked by eye
  (dashboard/housekeeping.py): an overview of counts in groups - to review,
  files, tags and places - and dashboard/housekeeping/<section>/, one
  section's list (housekeeping/<section>.html). Staff who may delete content
  only. A POST of a selection shows what exactly would go
  (housekeeping_confirm.html); only a POST with confirm=1 deletes, and then
  it's back to the section."""
  template_name = 'dashboard/housekeeping.html'

  def dispatch(self, request, *args, **kwargs):
    if not housekeeping.may_housekeep(request.user):
      raise Http404
    section = kwargs.get('section')
    if section and section not in housekeeping.SECTION_BY_NAME:
      raise Http404
    return super().dispatch(request, *args, **kwargs)

  def get_template_names(self):
    return ['dashboard/housekeeping_section.html' if self.kwargs.get('section') else self.template_name]

  def get_context_data(self, **kwargs):
    context = super().get_context_data(**kwargs)
    section = self.kwargs.get('section')
    if not section:
      context['groups'] = housekeeping.overview()
      return context
    label, name, find = housekeeping.SECTION_BY_NAME[section]
    items = find()
    if section == 'deleted':
      housekeeping.attach_admin_urls(items, self.request.user)   # their own page is gone
    if section == 'source-names':
      from content.sources import source_names_overview
      context['named_sources'] = source_names_overview()[0]   # read-only: the list itself
    context.update({
      'section': section, 'label': label, 'count': len(items), name: items,
      'section_template': f'dashboard/housekeeping/{section}.html',
      'may_delete_tags': housekeeping.may_delete(self.request.user, 'tags'),
      'may_delete_places': housekeeping.may_delete(self.request.user, 'places'),
    })
    return context

  def back(self):
    """After a delete: the section it was done in."""
    section = self.kwargs.get('section')
    return redirect('dashboard:housekeeping_section', section) if section else redirect('dashboard:housekeeping')

  def post(self, request, *args, **kwargs):
    action = request.POST.get('action')
    if action == 'purge':
      items = housekeeping.selected_deleted(request.POST.getlist('item'))
      if request.POST.get('confirm') == '1':
        gone = housekeeping.purge(items, request.user)
        messages.success(request, ngettext("%(n)s record purged.", "%(n)s records purged.", gone) % {'n': gone})
        return self.back()
      housekeeping.attach_admin_urls(housekeeping.attach_consequences(items), request.user)
      return self.render_to_response({'action': action, 'items': items}, template_name='dashboard/housekeeping_confirm.html')
    if action == 'files':
      names = [name for name in request.POST.getlist('file') if housekeeping.safe_name(name)]
      known = housekeeping.stored_names()
      names = [name for name in names if name not in known]
      if request.POST.get('confirm') == '1':
        gone = housekeeping.delete_files(names)
        messages.success(request, ngettext("%(n)s file deleted.", "%(n)s files deleted.", gone) % {'n': gone})
        return self.back()
      files = [{'name': name, 'image': housekeeping.is_image_name(name)} for name in names]
      return self.render_to_response({'action': action, 'files': files}, template_name='dashboard/housekeeping_confirm.html')
    if action in ('tags', 'places'):
      if not housekeeping.may_delete(request.user, action):
        raise Http404
      objects = housekeeping.selected_unused(action, request.POST.getlist('object'))
      if request.POST.get('confirm') == '1':
        gone = housekeeping.delete_unused(objects, request.user)
        message = ngettext("%(n)s tag deleted.", "%(n)s tags deleted.", gone) if action == 'tags' else ngettext("%(n)s place deleted.", "%(n)s places deleted.", gone)
        messages.success(request, message % {'n': gone})
        return self.back()
      return self.render_to_response({'action': action, 'objects': objects}, template_name='dashboard/housekeeping_confirm.html')
    messages.error(request, _("Nothing selected."))
    return self.back()

  def render_to_response(self, context, template_name=None, **kwargs):
    if template_name:
      from django.template.response import TemplateResponse
      context.setdefault('section', self.kwargs.get('section'))   # the confirmation's way back
      return TemplateResponse(self.request, template_name, context)
    return super().render_to_response(context, **kwargs)


@require_GET
def housekeeping_preview(request):
  """dashboard/housekeeping/preview/?token=|?name= - a small thumbnail of
  an item (any status: a deleted one is hidden everywhere else) or of a
  file without a record, for the housekeeping page. Staff who may delete
  content only; a name only under content/."""
  from content.models import Content
  from sorl.thumbnail import get_thumbnail
  if not housekeeping.may_housekeep(request.user):
    raise Http404
  token = request.GET.get('token')
  if token:
    item = get_object_or_404(Content, token=token)
    if not item.file or item.media_type != 'image':
      raise Http404
    source = item.file
  else:
    name = housekeeping.safe_name(request.GET.get('name', ''))
    if name is None or not housekeeping.is_image_name(name):
      raise Http404
    source = name
  thumbnail = get_thumbnail(source, '160x160', crop='center')
  from django.core.files.storage import default_storage
  if not default_storage.exists(thumbnail.name):
    raise Http404
  return sendfile(request, default_storage.path(thumbnail.name), attachment=False)


class AccountsView(TemplateView):
  """dashboard/accounts/ - accounts waiting for approval (approve / decline)
  and every active account's last sign-in and last activity
  (dashboard/accounts.py). Staff who may change users only. With login
  links on (cmnsd CMNSD_LOGIN_LINKS): "send login link" per account - its
  open invite shown, to revoke - "copy login link" for a superuser, and
  "approve and send" for one waiting. Approve mails them that they can
  sign in (cmnsd registration.send_approved)."""
  template_name = 'dashboard/accounts.html'

  def dispatch(self, request, *args, **kwargs):
    if not accounts.may_manage_accounts(request.user):
      raise Http404
    return super().dispatch(request, *args, **kwargs)

  def get_context_data(self, **kwargs):
    context = super().get_context_data(**kwargs)
    context.update({'waiting': list(accounts.waiting()), 'active': accounts.activity()})
    from cmnsd import login_links
    context['login_links'] = login_links.enabled()
    if context['login_links']:
      accounts.attach_login_links([*context['waiting'], *context['active']], self.request.user)
      context['may_copy_login_links'] = login_links.may_copy(self.request.user)
    return context

  def post(self, request, *args, **kwargs):
    from django.contrib.auth import get_user_model
    account = get_object_or_404(get_user_model(), pk=request.POST.get('account'))
    name = account.username
    action = request.POST.get('action')
    if action in ('approve', 'approve_send') and accounts.approve(account):
      messages.success(request, _("%(name)s can sign in now.") % {'name': name})
      if action == 'approve':
        # Tell them (cmnsd registration.send_approved) - "approve and send"
        # mails them a login link instead.
        from cmnsd import registration
        if not account.email:
          messages.warning(request, _("%(name)s has no email address - let them know yourself.") % {'name': name})
        else:
          try:
            registration.send_approved(request, account)
          except Exception:
            messages.error(request, _("The mail to %(name)s didn't go out - let them know yourself.") % {'name': name})
          else:
            messages.info(request, _("%(name)s has been sent an email.") % {'name': name})
      if action == 'approve_send':
        # On to the send page (message, page to land on) - and back here.
        return redirect(reverse('login_link_send') + '?' + urlencode({'user': account.pk, 'back': reverse('dashboard:accounts')}))
    elif request.POST.get('action') == 'decline' and accounts.decline(account):
      messages.success(request, _("%(name)s was declined and removed.") % {'name': name})
    else:
      messages.error(request, _("%(name)s isn't waiting for approval.") % {'name': name})
    return redirect('dashboard:accounts')
