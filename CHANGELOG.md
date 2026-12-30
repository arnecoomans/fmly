# Changelog

## [26.10.2] (unreleased)

### Under the hood
- **Filters with a chip in one place** - *added in a period*, *added by* and *from a source*: `core/filters/` (`added.py`, `added_by.py`, a shared `chip()`), one chip template `core/_filter_chip.html` for those and the people list's family name
- **Upgrading packages** in one step: `upgrade.sh` lists what's outdated, upgrades it (majors only when asked), raises the minimum versions in the requirements files to what's installed, and runs the checks and tests. The next deploy installs the same versions on the server. Minimum versions raised to the current releases, among them Django 6.1.4. cmnsd: `cmnsd/resources/upgrade.sh`
- **The change log in the admin** - every change, made on the site's pages or in the admin, as one read-only list: who, what and when, filtered by user, kind of object and action, by date, and searchable. Until now only per object (*History*). cmnsd: `cmnsd/admin/log.py`
- cmnsd: **range filters** on a list - `?<field>__gte=` (`__gt`, `__lt`, `__lte`) on a date, timestamp, time or number field, and `@api_model(filter_fields=[...])` for a field that may be filtered on without being readable through the API. Items, people and events allow `date_created`

### New
- **Rename "family" visibility** - `CMNSD_VISIBILITY_FAMILY_LABEL=Friends` in `.env` gives the level between community and private another name, for a site where it means friends. Only the name: who may see what stays the same. The preferences list of people who see it is named after it too.
- **Family tree** - everyone in the family as one graph (*More* → *Family tree*), and the possibly-family people as their own: couples side by side, children hanging from between their parents on curved lines, children without a family of their own stacked in a small block so a large family stays narrow. Portrait, gender (tone and ♂/♀), birth name and years per person, tinted by the family they were born into (each of `FAMILIES` its own colour, up to 12, then round again); click to open their page, point at someone to light up their lines, find by name, `?person=` opens on someone. A path between two people (starting at yourself): blood first, through a marriage only where there's no blood line - lit up in the tree and spelled out above it (Bert ⚭ Corry ↑ Willem ↓ ...); where it turns at a common ancestor, both parents when it's both (Piet & Marie), as *your line* does. Only who you may see is in it - hidden people are left out, not disguised. Laid out in the browser (ELK).
- **Transcripts** - a list of every transcript you may read (*More* → *Transcripts*), newest change first: the item, the language, original or translation, and the start of the text. Filter by language - only the languages there are, with counts - and search in the transcript text only; with a search, the passage around the hit shows, the hit marked.
- **What's public, for a visitor** - signed out, the dashboard says what of the archive is open to everyone when anything is: how many people and photos and documents, each a link, and the newest four as cards. Nothing public: the welcome as before
- **People list opens on a group with people** - without a chosen group, /people/ opens on family, or else the first of possibly family and outsiders with someone to see (signed out, perhaps only possibly family). A group without anyone to see loses its link, and so does a family (Coomans, Bake) - not "all", not the one you chose
- **Events on content cards** - a card linked to an event says so after the type: "civil record · birth", "advertisement · death". A residence, a historical or another event gets the symbol the timelines use instead of the word, and so do mixed kinds: "✱ †" for a birth and a death - the word on hover. A card without either has no event.
- **@mention a tag, or #tag it** - tags join people, items, events, places and notes in the @ picker of every text, and *#indie* searches the tags alone (cmnsd: `CMNSD_MENTION_HASH_MODELS`) - never a heading (`# `, `##`) or a link's anchor; stored as any mention. A tag's page shows *mentioned in*
- **Publish an item with its pages** - an item in parts with draft pages gets *Publish with its pages (n)* by its status: the whole and its draft pages at once, draft to published only (a deleted or revoked page stays so). In the inbox a draft page shows under its whole - one row, *+ n draft pages*, with the same button - also pages added to an item that's published already. The dashboard's inbox block the same: one thumbnail per item, its draft pages counted in the corner
- **Parts take over their whole's kind, type and language** - uploaded into a whole or grouped in the inbox, a page gets the whole's kind (a page of a document or book: a document), visibility, document type and language - or a photo's kind; an existing item added as a part only what it has nothing of yet. Not the date, people or places (`content/parts.py` take_over)
- **Transcribe: move the divider** - drag the bar between the image and the text (or arrow keys on it) to give either side more room, 20 to 80 percent; double-click for half and half. Remembered in the browser; the image keeps its zoom. On a narrow text side the Delpher and OCR buttons sit side by side, their explanation in the tooltip
- **Dates from Delpher** - `delpher_dates` gives an item with a Delpher newspaper source and no year the day the paper came out, from the same page title as its paper (15 a run, `--limit`, `--start`, `--token`, `--dry-run`); `delpher_dates --pending` in `.post_update.sh` says when there are any. The three Delpher commands share one base (`content/management/commands/_delpher.py`)
- **A biography in sections** - in edit mode, a biography with headings shows per section, each with its own pencil, and *+ section* after them - as a note's text (one shared template: `core/_text_sections.html`)
- **Two event kinds: baptism and education** - a baptism names itself, as a birth (GEDCOM BAPM; before 1811 often the only record); education - school, an exam, a degree - keeps its title (GEDCOM EDUC). Each with its symbol and its pill on the events list
- **How it grew: events by kind** - a view of its own (`?by=events`): births, deaths, marriages, history and other events, in total and added per period, each number leading to that kind's events of the period; and as an image to share
- **How it grew: the last 60 days, and photos apart from artworks** - a *last 60 days* period above the chart (by day), and photos and artworks each their own line and bar, by kind and by date
- **Start again on the transcribe page** - removes this transcript, after an "are you sure", and opens a new one in its place: for an automatic text that's of no use (with the permission to remove and add transcripts)
- **A Delpher hint after an update** - `delpher_sources --pending` counts the newspaper items without a paper's tag, fetching nothing, and says to run `delpher_sources` (silent when there are none); `.post_update.sh` runs it
- **Documents without a transcript: Delpher first** - items with a Delpher link at the top of the list (quick: Delpher has the text), then newest first
- **People without parents: the family first** - born with one of the archive's family names (`FAMILIES`) at the top of the list, then who married in
- **Loose ends in two groups** - *high impact* first (comments wider than their item, marked, a role, documentation for events, a date, a birth or death, people on pictures), then *low impact*, folding (parents, colonial place names, a source for published documents, transcripts, places on their own, low resolution), each most pressing first
- **A total per group on the tags page** - a heading such as *Krant* counts what it and every tag below it hold, an item in two of them once
- **Newspapers from Delpher** - `manage.py delpher_sources` tags an item with a Delpher newspaper source with its paper, under *Krant*, by its short name (*De locomotief*, without the subtitle), read from the Delpher page. A tag with the long name is renamed to the short one; an item with another paper's tag is only reported. At most 15 pages a run (`--limit N`, `--limit 0` for all), `manage.py delpher_sources_check` for the items tagged already (in batches: `--start N`, the summary gives the next), `--token <token>` (repeatable) for given items, `--dry-run`
- **No weekday before 12 May 1701** - until then the Dutch provinces switched from the Julian to the Gregorian calendar one by one, so an older day can't be pinned to a calendar: event, birth and death dates show no weekday but an info icon saying why, and a person born then gets no star sign. The cut-off is a setting (`GREGORIAN_SINCE`)
- **A new event stands out** - after *add an event* on a person's page, the page comes back with the new event highlighted and scrolled into view, instead of a plain reload. cmnsd: `data-cmnsd-create-via` on a create button (dialog.js, via.js) (#520)
- **Source names in housekeeping** - read-only: the sites a web-address source reads as, how many items use each, and the hosts without a name, most used first - candidates to add (#513)
- **Colonial place names after independence** - a loose end: events from 17 August 1945 with a place under *Nederlands Indië*, to move to the place under Indonesia - or *fine as it is*. A date that could be either side is listed too (#516)
- **Mentioned** - a role for a person on an item: named in it without it being about them - a witness on a marriage record, a name in a clipping or a letter. The weakest role, last in the menu and the pills
- **Uses this site** - a person whose account is linked to them shows, under their profile card, what they added: photos & documents, people, events, comments, notes (each a link to its list *added by* them), and their latest places and tags. For anyone signed in: it opens up someone's line of research (#512)
- **Why they'd like an account** - with approval on, registering asks who someone is and how they're related to the family; shown under *Accounts* → waiting for approval, in the notification mail and in the admin. cmnsd: `CMNSD_REGISTRATION_REASON` (follows approval unless set) and `CMNSD_REGISTRATION_REASON_HELP` ([#502](https://github.com/arnecoomans/fmly/issues/502))
- **Approved? They hear it** - *Approve* under *Accounts* mails them that they can sign in (the sign-in page, their username); after registering they read that this mail will come, and signing in before approval says the account is waiting - not "wrong password". cmnsd: `registration.send_approved`
- **The archive over the years** - how many items, people, events and transcripts the archive held, and how many were added when: the totals as a line per kind - starting where its first record came in, no line along zero - what was added as bars, FMLY 3.0's move marked. *Everything*, *last 12 months* or *since FMLY 3.0*; click a bar to zoom in - by month, by week, down to days - each view its own address. The numbers as a table too. As you may see them, counted as the dashboard's numbers (the same code), linked from there: *how it grew*. *Items by kind*: documents, photos & artworks, books and other items. *Download as image*: the view shown as a square, light picture for a post - title, period and the site on it (a PNG made in the browser). From a period - or any month, week or day in the table - to the items, people and events added then: the lists take *added* as a filter, shown as a chip. For everyone signed in ([#484](https://github.com/arnecoomans/fmly/issues/484))
- **From an item to its kind** - the kind above an item (*Book*, *Photo*) leads to the list of all of them, and its type (*Portrait*, *Newspaper*) - now a label of its own - to all of that type
- **The archive over the years, by date** - a third view: items by their own date, events by when they happened and family members alive, per decade - what's known of each stretch of the family's past, against how many there were, and where events have little behind them. Books left out (their date is when they were published); what has no year counted below; the numbers as a table, and as an image to download like the other views
- **Each chart on its own** - *download as image* offers the whole view or each of its panels: in the archive, added per month (week, day); by date items, events or family members alive

- **A person's address follows their name and years** - `person/<token>/anna-maria-jansen-de-vries-1921-2013/`: given names, married name, last name at birth, born and died - no "née", nickname or called name. Changes with a name, or a birth or death; an open page keeps its address, the old one redirects. `person/<slug>/` without the token no longer finds anyone. **After deploying:** `manage.py update_slugs` (`--dry-run` first) - the old site's slugs and the first ones of this site follow ([#503](https://github.com/arnecoomans/fmly/issues/503))
- **Your line** - on a person's page: for an ancestor or descendant every generation between them and you, the eldest first, each with what they are to you - which of her children you descend from; for anyone else **how you're related**, folded - the ancestors you share on top, their side and your side below, someone married in after ⚭. Point at a name for their birth and death. A chain in a family's rows marks your ancestors and descendants. No depth limit; people you may not see by name as initials. For family, seen from an account linked to its person. *What they are to you* now goes by the same family graph: one query instead of one per generation ([#506](https://github.com/arnecoomans/fmly/issues/506))
- **How old they were** - on a timeline, a parent's, partner's or child's death gives their age then, beside their name; the row's own age is still the person's
- **Tags on events** - in edit mode on an event's page, as on an item or a person: a theme across kinds and years (repatriation, the Japanese occupation), shown on the tag's page with its items and people; or *Loose end* as a reminder, listed under *marked as a loose end*. A tag's count includes its events - also on /tags/, where a tag on events only was missing. Housekeeping counts a tag's events - not unused, and named when it's purged ([#505](https://github.com/arnecoomans/fmly/issues/505))
- **An event's tags wherever it's listed** - under it, small: on a person's timeline, the events overview, the calendar, the dashboard, a place's and an item's page, the loose ends - a theme (verwantenhuwelijk) with the event, *Loose end* too
- **Browse by family name** - on a person's page their last name and married name lead to everyone born or married with that name (`/people/?family_name=`): exact, capitals aside, family and outsiders alike, as a chip with × - a search stays within it. Under it, up to five names that hold it - de Menthon Bake, van den Wall Bake - each its own list, and a search for the name. The archive's families as pills above the people list: `FAMILIES` in .env (default Coomans, Bake). cmnsd: `api_filter_q(name, value, request)`, a model's own list filters ([#504](https://github.com/arnecoomans/fmly/issues/504))
- **The people list in another order** - by name (A–Z) stays the default; *recently added* gives the newest first, by the month they were added - the line you've been working on - and *born* the oldest first, by century, an unknown birth year last. Searching and the filters keep the order; not remembered ([#507](https://github.com/arnecoomans/fmly/issues/507))
- **Mails the site sends** - under *Accounts*, every mail with example data: when it goes out, to whom, the subject, as it arrives and as plain text, in English or Dutch - nothing sent. cmnsd: `cmnsd/mails.py` renders them for sending and for the preview alike; the mail about a new registration is now a template too (`auth/mail/registration_notify*`)
- **Published documents without a source** - a loose end: newspaper clippings, advertisements and publication excerpts with an empty *source* - which paper, which date, a Delpher link, which book - newest first, with their type and a bar of how many have one; *fine as it is* where there's none to give
- **More from this source** - on an item, *n more from this source* when other items have exactly the same source; it opens the photos & documents list narrowed to it, with the source as a chip above (#510)
- **A source reads as its site** - a web address shows as the name of its site (*Delpher*, *CBG Verzamelingen*, *Stadsarchief Rotterdam*), the address on hover and in edit mode; a site not on the list shows its address without www. (#511)

### Fixes
- **Visibility colours in Dutch** - the visibility pill and badge took their colour from the translated name, so in Dutch they had none. They now use a fixed key.
- **Tables in a transcript** - a wide table (a register entry) scrolls sideways inside the transcript, compact and in sans, instead of being cut off under "read more" or spilling over the column after an edit.
- **"View larger" over a name in *who is where*** - the photo's title showed while the names are on it, where a click doesn't open it larger: set aside while the frames show, back with *the photo only* (cmnsd regions.js)
- **Search with a common word slow** - initials like *A.* match hundreds of event descriptions, and every event found was named with two queries of its own (its people, its places) to rank it - now all at once (`EventQuerySet.for_list`): 700 queries down to 20. And a search of several words - *w. a. van den wall* - slow: each word joined an event's people and places again, multiplied into each other; now each word is a subquery of its own (cmnsd): 711 ms down to 35
- **An email address registered twice** - registering with an address that already had an account made a second account. Now there's no second account: the address is told it has one - username, signing in, a new password, or that it's still waiting for approval - at most once an hour, and the visitor gets the usual answer, so the form doesn't reveal who has an account. *Profile* refuses an address another account uses (cmnsd)
- **An apostrophe in the site's name** showed as `&#x27;` in mail subjects (approved, login link) - subjects are no longer escaped as HTML (cmnsd)
- **Registration mails that didn't arrive left no trace** - the mail about a new registration failed silently, and a failing approval mail only told staff on the page: both are now logged with the reason (cmnsd), a sent approval mail too. Accounts needing approval without `REGISTRATION_NOTIFY_EMAIL` set: a warning in `manage.py check` (`cmnsd.auth.W003`) - shown after each update
- **A new picture's thumbnail could go missing** - asked for in several sizes at once (a page showing it as a card and larger), one request could leave the picture unknown to the other: no thumbnail that time, an error page while developing (sorl-thumbnail: *not in kvstore*). Its record is now stored again and the thumbnail made (`content/thumbnail_kvstore.py`)
- Registering without approval failed with more than one sign-in backend (cmnsd's throttle): the new account is now signed in with the backend named
- Housekeeping: **deleted and revoked tags** were missing from *deleted, to purge* and *revoked, to review*. A tag is purged with its links - what carries it stays - but not while tags sit under it; a deleted tag no longer shows under *unused tags*

## [26.10.1] - 2026-11-28

FMLY3 in Dutch, who is where on a photo, login links and two security fixes - and a month of smaller steps in adding people, events and their documentation.

### New
- **Nederlands** - the whole site in Dutch (je, stuk, leden): the browser's language by default - also before signing in - or a choice in the preferences; FMLY3's strings and cmnsd's, which cmnsd now carries itself. Pages say which language they're in (`<html lang>`), for screen readers and browsers
- **Who is where on a photo** - a frame around each person whose place is known: their name on hover (or a tap), a question mark for possibly depicted, linked with their card; *the photo only* or *who is where* under the photo, remembered. In edit mode: point out, redraw, remove, and *use as portrait* for someone without one. Works on a phone too. *Use as portrait* replaces the old *portrait of* picker on the item's page. The frames started from the portrait crops ([#480](https://github.com/arnecoomans/fmly/issues/480))
- **Birth and death when adding someone** - the new-person dialog (and /people/new/) has a *born* and a *died* row: date and place, or *died, details unknown*; each becomes their birth or death event, an empty row none. *Died* opens by itself when adding a parent - no more opening their page for the basics
- **Login links** - staff mail a family member a link that signs them in once (an invite, from the admin or *Accounts* - which now shows each account's email address and open link, and *approve and send* for a new one - with a message and a page to land on); the sign-in page offers *Mail me a login link*. Stored as a hash, revocable, only through a button (mail scanners), never for inactive accounts; to yourself too, to sign in on another device. Off unless `CMNSD_LOGIN_LINKS=True` in .env. Signing in without a page to return to - by password or link - now lands on the dashboard, not the profile ([#492](https://github.com/arnecoomans/fmly/issues/492))
- **Copy a login link** - for a superuser, on *Accounts*: a login link not mailed but shown once, to copy or share in a chat or a text - also for someone without an email address. Superusers only: whoever has it signs in as that person. The accounts' actions are icons now, and an open link can be revoked right there
- **Make an event from an item** - under *Events* in edit mode: one dialog makes the event a dated item documents, on its date, its name as the title to rewrite, with its places and people to tick; who it replaces moves from the item to the event, who's on it or made it stays on both. On a page of a document, that page is the proof ([#487](https://github.com/arnecoomans/fmly/issues/487))
- **Documentation from an event** - in edit mode under *documented by*: drop files, each a draft in your inbox linked as the event's proof - not to its people, date or places; a file already in the archive is linked instead
- **Date and places from the event** - an item documenting an event, without a date or places of its own: in edit mode, *from the event* copies the event's date (with how sure it is) or its places with one click - offered, never set by itself
- **Add pages to an item** - in edit mode under *Parts*: drop files, and each becomes the next part, in name order - taking over the whole's visibility, and for a document or book its kind; a loose item with the same file becomes the part ([#485](https://github.com/arnecoomans/fmly/issues/485))
- **A document's pages, gathered** - the whole's page shows the people and events of its pages: *on its pages*, *documented by its pages*, each with the page number
- **Comment visibility** - each comment shows who may read it; a new comment takes its item's visibility, may be narrower, never wider; changeable by its author or staff in edit mode. Changing an item's visibility changes no comment by itself: a notice offers to narrow the wider ones (or, made wider, to widen the narrower ones: your own, or as staff all of them), and the loose end *comments wider than their item* shows where an item was narrowed after them - on purpose, or by mistake ([#481](https://github.com/arnecoomans/fmly/issues/481))
- **A tag's visibility and status** - on its page in edit mode, as for an item: who may see it, and publish a concept. A parent you may not see doesn't exist for you: its children read as tags of their own - in chips, the picker, search, the path on their page and /tags/; the parent's page says how many of its tags are wider
- **Artwork** - a new kind for what's made by hand - a painting, drawing, miniature, silhouette, engraving: a picture like a photo, with its kinds (*kind of picture*), so a painted portrait suggests *subject*, can be someone's portrait and counts among pictures without people (the loose end, renamed from *photos without people*); *object* is for things kept
- **Point out a portrait's sitter** - on a photo or an artwork, the *subject* can be pointed out too, so a portrait's sitter gets *point out* and *use as portrait*; on a document a subject still can't
- **Correspondence** - a kind of document for letters, postcards and telegrams between two people, or a person and an organisation (the Oorlogsgravenstichting, help during repatriation): its writer the *creator*, who it's sent to the *addressee*; worth transcribing
- **Search by initials** - *P.W.A. Coomans*, *p. w. a.* or *pwa* finds Pieter Willem Anthonie Coomans, as documents name people; *Ch.* finds Christiaan. Also for an event's people and a book's authors; on the search page, people named by every word first
- **The other parent as partner** - in edit mode the partner picker suggests the other parent of a child who has both parents but no recorded partnership: one click links them, as the parent picker suggests a parent's partner
- **A long note in sections** - in edit mode a note with headings has a pencil per section - a heading and what follows - and *+ section* at the end; the whole text stays one, its pencil at the bottom
- **An event needs a year** - except a birth or a death: without one it had no place on any timeline and seemed lost. Not sure: a guess with *ca.*. Refused when adding, when removing the year, and when an undated birth becomes another kind
- **A source cited counts** - an event without documentation whose description cites a source (a link, *Bron:*, *Uit:*) is done, its source outside the archive: listed apart under *source cited* on the loose end, a third part in its bar; a pill per kind to work through one kind at a time
- **People linked twice** - Housekeeping lists people linked to a document that also documents their event: the event shows it on their page already, so the direct link can go where the document is evidence, not theirs. The rule - evidence to the event, what's theirs to the person - in the usage docs
- **Purge people, events, notes and comments** - housekeeping's *deleted items* lists every deleted kind, with what goes along: a person takes the events only they are in, never purged while linked to a user account; mentions of it are counted. Each links to what it's about - a person's family and namesakes, an event's people and places - and to the admin, to check why it was deleted (a double?) before it goes
- **Tag counts** - a tag counts the people and notes it holds too, not only items: *Loose end* on three people no longer says 0
- **Quiet transcripts on photos** - on a photo, an object or a recording the transcript shows once there is one; in edit mode a small *+ transcript*

### Security
- **Cookies only over HTTPS** - the session and form cookies never go out on a plain `http://` request (on unless DEBUG); **HSTS** from .env (`SECURE_HSTS_SECONDS`, off by default). Behind nginx (`CMNSD_PROXY_COUNT`), Django knows a request came in over HTTPS - mailed login links start with `https://` ([#494](https://github.com/arnecoomans/fmly/issues/494))
- **Password guesses are limited** - 5 failed sign-ins for one username, or 20 from one address, within 15 minutes, and the next is refused, the right password too, until the time has passed; the sign-in page says so, and offers a login link. Also the admin's sign-in. In cmnsd (`login_throttle.py`), counted in a cache now shared by the workers (the database: `createcachetable`, in .post_update.sh). Sign-ins in the log show the visitor's address (`CMNSD_PROXY_COUNT=1` in .env behind nginx) ([#495](https://github.com/arnecoomans/fmly/issues/495))
- [Bugfix] An uploaded file that isn't media (an SVG, an HTML page) opened as a page of the site, so a script in it ran as the viewer. Now only images, PDFs, audio and video open in the browser; anything else downloads under its own name. Every file but a PDF is served sandboxed

### Fixes
- [Bugfix] A parent made from a typed path ("Indozoektpost: 04" in a tag picker) started as a concept no one saw: it now starts as its child - published, as visible (cmnsd `HierarchyMixin`)
- [Bugfix] A file replaced in the admin (a better scan) kept the old file's checksum and name: an upload of the old file pointed to it, the new one wasn't recognised. Now it gets its own
- [Bugfix] Marking a spot on a photo could open the lightbox as the mouse or finger let go
- Facebook and Instagram downloads (*868916360_937493495867917_…_n.jpg*) count as meaningless file names: the item's slug names the file

### Under the hood
- **An account's person in the admin** - on the account's own page, under personal info: who it is in the family, chosen by name and year of birth among the living people without an account yet, the most likely one suggested first by the account's name and email address (*Jordy Coomans* → Jordy Michael Coomans; a shared last name alone suggests no one), then the rest grouped by family, possibly family and outsiders; changing it lets go of the earlier one. Before, only from the person's side (*related user*)
- **`manage.py content_add`** - for files too big for the web uploader (a long video, a podcast): copied to the server first, each becomes a draft in an inbox the uploader's way - checked for duplicates, read in chunks. `--user` (default: the first superuser), `--delete-source`; warns about a video or audio format browsers can't play. Documented in the management commands
- `.post_update.sh` no longer runs `content_checksums`: `Content.save()` sets a file's checksum and size whichever way it comes in; run it by hand after a bulk import of files, or with `--all` after a restore
- cmnsd: `RegionMixin` (a box on an image as fractions), `regions.js` (linked regions, marking on an image), `gallery.js` (which item shows)
- Person rows: their visibility, portrait and pointed-out icons in one line under the name; the row's styles in `components.css` (also loaded on an item's page)
- Time zone `Europe/Amsterdam` instead of `CET` - the place's own zone, not an abbreviation
- Web hosting: a Memory section - swap, and the next steps if a large scan still runs the server out of memory

## [26.10] - 2026-10-21 - FMLY 3.0

A ground-up rebuild: a new content design, centred on content and people instead of on separate records. FMLY 3.0 shares no code with FMLY 2 and starts from a new database, filled from the old one by the legacy import. What it does: [README.md](README.md); how to use it: [documentation/usage/](documentation/usage/readme.md).

### New
- **Dashboard** - on this day and the coming week (births, marriages, deaths and history) and the calendar, recently added, from the archive, the latest comments, an inbox for uploads, loose ends to complete, and your own place in the archive; blocks fold, remembered per user
- **People** - names, birth and death with partial dates (ca., before, after), parents, partners and children edited on the person's page, a life timeline with ages
- **Transcripts as written, with a little Markdown** - headings, bold and italic, tables and mentions; nothing that changes a character (no lists or HTML; a footnote asterisk stays one); select words and *@ mention* to link who's named - the words stay as written, and the item shows under *mentioned in* ([#474](https://github.com/arnecoomans/fmly/issues/474))
- **One birth, one death** - a person has one of each, and each is one person's: refused on every way in, and Housekeeping lists what's from before
- **Same day** - on a timeline, the events page and a place, a row on the exact date of the one above says *same day*: twins, a double wedding
- **Proof you can see** - an event's page shows the items documenting it as thumbnails, and *choose a page* narrows a document with parts down to the page that proves it; on a timeline its proof folds out from a line of icons; a person's *Content* adds *related content*: items documenting their own events, not linked to them
- **Event rows read short** - a timeline, the dashboard, an item's or a place's page show an event's description up to its first blank line, with *read more* to the event's page
- **Roles of people on an item** - subject, creator, addressee, depicted, possibly depicted or owner - in that order of weight - chosen per person in edit mode and shown under their name; a person's *Content* filters by role. Existing links have no role yet: the loose end *people on items without a role*, with a bar, lists them - set there, or with one click to the role the item's kind suggests (a portrait: subject; a group photo: depicted) ([#471](https://github.com/arnecoomans/fmly/issues/471))
- **Event kinds: engagement, appointment, discharge** - an engagement names itself (as a marriage, without making partners); an appointment or discharge says which in its title. For GEDCOM: ENGA, OCCU, RETI
- **Mentions that lead nowhere** - housekeeping lists mentions of what's gone, revoked or deleted; *remove link* keeps the words. Revoking or deleting something that's mentioned warns first, a mentioned place doesn't count as unused, pickers and `@` no longer offer what's revoked or deleted, *revoked, to review* lists people, events and notes too, and mentioning something not every reader sees (family only, private, a draft) shows a pill while choosing and a warning on save
- **Mentioned in** - a person's, item's, event's, place's or note's page lists the biographies, descriptions, notes and comments that mention it - those you may read ([#470](https://github.com/arnecoomans/fmly/issues/470))
- **@ to mention** - in a biography, description, note or comment, `@` and a few letters list what you may mention, by kind; choosing writes the mention - or, after `[your own words](@`, only its address ([#469](https://github.com/arnecoomans/fmly/issues/469))
- **Mentions** - `[Eric](person:…)` in a biography, description, note or comment links to that person, item, event, place or note - only for who may see it; anyone else sees the text, a person's name as initials ([#468](https://github.com/arnecoomans/fmly/issues/468))
- **Preferences save themselves** - each change is saved at once, with "Saved" to confirm; a new language reloads the page in it ([#461](https://github.com/arnecoomans/fmly/issues/461))
- **Loose end: events without documentation** - the events with people that no item proves yet, each person's together, with a bar for how many are proven
- **PDF previews** - a PDF's first page as its thumbnail in lists, on the dashboard and in pickers, made on upload (pypdfium2); the thumbnail crop works on it too
- **Event title** - one field for what an event was or what it's called (it used to be title *and* own label, which held the same text); not asked for births, deaths, marriages and divorces; the new-event dialog says "unknown" for the place only once one's removed, and takes the item documenting it
- **Residence** - an event for proof someone lived somewhere without knowing when they moved there, from a source outside the archive ([#465](https://github.com/arnecoomans/fmly/issues/465))
- **History on the timeline** - a historical event can be *background for* another event: its people see it on their timeline, and it no longer shows for everyone; people linked to a historical event don't hide it from others; *with historic events / own events* on the timeline, remembered ([#464](https://github.com/arnecoomans/fmly/issues/464))
- **Add content from a person's page** - in edit mode, files dropped there become drafts already linked to that person; a file in the archive already gets them linked ([#456](https://github.com/arnecoomans/fmly/issues/456))
- **Photos & documents** - one kind of content for photos, documents, books, objects and recordings, with their parts; who is on a photo, dates and places, transcripts with OCR
- **Events and places** as pages of their own, linking people and content
- **Favorites** - a heart on an item's page, shared: who favorited it, family favorites on the dashboard, your own list, and a *most favorited* sort ([#453](https://github.com/arnecoomans/fmly/issues/453))
- **Research** - notes with questions, leads and conclusions; one search across everything, including transcripts and biographies, ignoring accents (Riede finds Riedé); comments
- **Edit mode** - change things on the page itself; every change in the admin history
- **Privacy** - community-visible by default, family-visible and private where needed, drafts until published; no external services, everything loaded from the site itself

### Under the hood
- Built on **cmnsd 3** (git submodule, branch `fmly`): models with status and visibility, an API, edit mode and cmnsd.js - see `cmnsd/documentation/`
- Django 6, Python 3.14; files served through Django's access checks (sendfile with nginx); static files with hashed names
- Settings from `.env` - template: `.env.example`; mail through SMTP with `EMAIL_URL` (password resets, registrations)
- `manage.py gedcom_export <token> --depth N`: one person and N levels of partners and children as GEDCOM 5.5.1 - living people as initials, private people and outsiders left out ([#463](https://github.com/arnecoomans/fmly/issues/463), the download and the whole tree to follow)
- Apps: core, people, content, events, places, notes, dashboard - replacing the single `archive` app; the project package is now `fmly` (was `family`)

### Moving from FMLY 2
- New database, filled once from the FMLY 2 export by a legacy import; partners FMLY 2 only implied (two parents of a child) and book authors as text were then made explicit through loose ends. The import and those loose ends are removed again ([#457](https://github.com/arnecoomans/fmly/issues/457))
- Old person addresses (`/person/<slug>/`) redirect to the person's new page
- The last FMLY 2 version stays available as release 26.04.3

## [26.04.3] - final FMLY 2 release

- Birthday calendar: birthdays by month, with years of birth and death
- Books and collections: books with author, year, publisher, ISBN, cover, people and tags; collections ("Grandpa's shelf") with read status and notes per book
- Admin: "soft delete" and "restore" set the status (deleted / published) instead of the old `is_deleted` flag
- [Bugfix] Partners are now also found through a shared child, when no partner relation was recorded
- [Bugfix] Book pages redirected to a non-existing URL name after saving
- Update cmnsd and requirements

## [26.04.2]

### Query optimization — Image list view (~400 → 12 queries)
- Add `ImageQuerySet` and `ImageManager` to `archive/models/image.py` with `with_relations()`, `with_detail()`, `with_counts()`, `optimized()`, and `optimized_detail()` methods
- `with_relations()` uses `select_related` for category, category__parent, is_portrait_of and `prefetch_related` for people (with nested birth/death events), tags (with counts), in_group, loved_by
- `with_counts()` annotates comment_count, attachment_count, category_image_count, tag_count, group_count — eliminating per-row COUNT queries
- `ImageListView.get_paginator()` overridden to use `_clean_count` — prevents Django from wrapping the annotated queryset in a subquery for pagination COUNT
- `ImageListView.filter_objects()` uses the prefetch cache (`queryset.filter(visibility_frontpage=False).count()` remains, but main query is batched)
- Templates updated: `love.html` uses `|length` on prefetched `loved_by`; `attachments.html` uses `image.attachments.all` from cache; `in_group.html` uses `{% with %}` to avoid duplicate group image fetches

### Query optimization — Image detail view (29 → 20 queries)
- `ImageView.get_object()` now uses `Image.objects.optimized_detail()` instead of bare `get_object()` — enables prefetch batching for all related objects
- `in_group.html` refactored: `group.images.all` evaluated once per group via `{% with %}`, reused for count (`|length`) and iteration — removes 3 queries per group
- `actionlist.html` and `love.html` use `user.preference in image.loved_by.all` (prefetch cache) instead of `image in user.preference.favorites.all` (full favorites scan)

### Query optimization — Person detail view (200 → 31 queries)
- `PersonView.get_queryset()` uses `Image.objects.optimized()` — eliminates N+1 per image for category, people, tags, groups
- `PersonView` applies `with_counts()` after storing `_clean_count` and overrides `get_paginator()` — same paginator fix as image list view
- `Person.get_family()` now returns a plain Python list (evaluated once); `get_parents()`, `get_children()`, `get_partners()`, `get_siblings()` filter the list in Python — eliminates 3+ repeated family SQL queries per page load
- Nested `Prefetch('events', queryset=Event.objects.filter(type__in=['birth', 'death']))` added inside the people prefetch — batches birth/death lookups for all tagged persons in one query
- `Person.objects.optimized()` no longer calls `with_images()` — images are fetched by the ListView queryset, not the person object
- Family logic extracted to `archive/services/family_relations.py`; `_build_from_prefetch` uses already-prefetched `relation_down`/`relation_up` (zero extra queries for direct family); siblings fetched in one query with events pre-warmed via nested `Prefetch`; co-parents for children batched in one query and stored as `child.co_parents` — eliminates per-child `get_family()` DB fallback from template

### Query optimization — Person list view (1169 → 22 queries for 211 people)
- Add `PersonQuerySet.with_annotations()` — annotates `annotated_birth_year`, `annotated_death_year` (correlated subqueries) and `image_count`, `note_count` (COUNT annotations) on the queryset
- Add `PersonQuerySet.optimized_list()` and `PersonManager.optimized_list()` — used by `PersonListView` instead of `optimized()`
- `get_lifespan_data()` checks for `annotated_birth_year`/`annotated_death_year` first before falling back to the events prefetch — no migration or invalidation hooks required
- `person_link.html` updated to use `person.image_count`, `person.note_count`, and `person.get_lifespan_data` instead of per-person `.all.count` calls and `person.birth.year`/`person.death.year`

### Bugfix
- `person_family.html` used `.exists` and `.all` on `person.siblings`, `person.partners`, `person.children` — these now return Python lists after `get_family()` refactor; template updated to use list truthiness and direct iteration
- `without` template filter in `cmnsd/templatetags/queryset_filters.py` now handles list input in addition to querysets — required for children's co-parent display
- `Person.timeline()` used queryset union (`|`) on `get_parents()` and `get_children()` — now combines lists and passes ID lists to `Event.objects.filter(people__in=...)`

### Query optimization — Event model
- Add `EventQuerySet` and `EventManager` with `with_relations()` and `optimized()` — prefetches `people`, `locations`, `images`
- `Event.get_title()` replaced `.exists()` guards with truthiness checks on `.all()` — uses prefetch cache, avoids up to 4 queries per event
- `Event.image_count()` uses `len(self.images.all())` instead of `.count()` — uses prefetch cache
- `PersonQuerySet.with_events()` now also prefetches `events__people` — `get_title()` is cache-warm on person detail page

### Refactor
- `Group` and `Attachment` models extracted from `archive/models/image.py` to their own files (`group.py`, `attachment.py`); `__init__.py` updated
- Family relation logic extracted from `Person` model methods into `archive/services/family_relations.py`; model methods are now thin wrappers (`get_family`, `get_parents`, `get_children`, `get_partners`, `get_siblings`, `get_father`, `get_mother`)

## [26.04.1] - skipped
- [Bugfix] `Person.all_last_names()` and `all_places()` looped over all Person records in Python — replaced with `.values_list().distinct()` queries (2 queries each instead of N)
- [Bugfix] `Person.timeline()` fired one DB query per family member — replaced per-member loops with a single Event query using `Q` objects and subqueries
- [Bugfix] `get_safe_slug()` on Image fired a DB query on every loop iteration — now fetches conflicting slugs upfront in a single query and checks against a set
- Deleting a Person cascades and deletes their portrait Image - now it sets the remote relation as NULL. Migration required.
- Add Django Debug Toolbar when `DEBUG=True` — auto-enabled via conditional block in `settings.py` and `urls.py`
- Implement `.env` for secure hosting — `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, and `DATABASE_URL` moved out of `settings.py` into environment variables via `django-environ`; `settings.py` is now safe to commit; `.env.example` added as template
- Update cmnsd module to reflect changes made for cmpng
  - Implement improved naming and functionality of BaseModels
  - Implement improved naming of Mixins
  - Use newer version of Bootstrap CSS and JS
  - Use updated version of cmnsd.js
- Update translations
- Update requirements

## [26.04] - 2026-04-04

Long standing release.
