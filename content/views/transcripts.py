from django.db.models import Count
from django.views.generic import ListView

from ..languages import Language
from ..models import Content, Transcript


class TranscriptListView(ListView):
  """/content/transcripts/ - every transcript this viewer may read: as
  visible as its item (a transcript has no visibility of its own; parts
  included - a page of a book has its own). Newest change first, 30 per
  page.

  ?language=fr narrows to one language - the pills show only the
  languages there are, with counts. ?q= searches the transcript text only
  (not names or descriptions, as the content list does) - "where is this
  word written". Both combine; the pages keep them."""
  model = Transcript
  template_name = 'content/transcript_list.html'
  context_object_name = 'transcripts'
  paginate_by = 30

  def get_queryset(self):
    visible = Transcript.objects.filter(content__in=Content.objects.visible_to(self.request))
    self.query = (self.request.GET.get('q') or '').strip()
    if self.query:
      visible = visible.filter(text__icontains=self.query)
    # The pills count within the search, so a language with no hits for it
    # drops out - as the content list's kind pills do.
    self.counts = dict(visible.order_by().values_list('language').annotate(n=Count('pk')))
    language = self.request.GET.get('language') or ''
    self.language = language if language in self.counts else ''
    if self.language:
      visible = visible.filter(language=self.language)
    return visible.select_related('content').order_by('-date_modified', 'pk')

  def get_context_data(self, **kwargs):
    context = super().get_context_data(**kwargs)
    labels = dict(Language.choices)
    context['languages'] = [(code, labels.get(code, code), n) for code, n in sorted(self.counts.items(), key=lambda kv: (-kv[1], str(labels.get(kv[0], kv[0]))))]
    context['total'] = sum(self.counts.values())
    context['active_language'] = self.language
    context['query'] = self.query
    return context
