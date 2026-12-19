# Photos & documents

"Photos & documents" holds everything uploaded to the archive: photos, artworks, documents like letters and civil records, newspaper clippings, books, objects and recordings. Each item has a page with the image, what's known about it, and who's on it.

## Adding content

For editors: *More* → **Add content**, or drop files on the dashboard. Several files at once is fine - they're uploaded one by one, in name order. On a person's page in edit mode, the dropzone in *Content* adds files already linked to that person ([People](people.md)).

- A file that's **already in the archive** is recognised and not added twice.
- Each upload becomes a **draft** in your **inbox**: visible only to you until you publish it.
- **Too big for the browser** - over about 1 GB, or too slow to send within 5 minutes (a long video, a podcast): on the server, with `manage.py content_add` ([Management commands](../developer/management-commands.md)). The file lands as a draft in an inbox, as any upload.

## The inbox

Your drafts, in the order they were scanned or taken. Open one to describe it; **next in inbox** takes you to the next.

**Make these one item:** select several drafts - the pages of a letter, the front and back of a photo - and they become one item with pages. The first selected is the whole, the others its pages, in order.

On an item with pages - the whole and each of its pages alike - the arrows on the image browse through all of them in place, starting at the one you're on; full-screen too. A page's thumbnail under *Parts* opens that page itself - its own details, people and transcript. The whole's page also shows what its pages are linked to - *on its pages* under People, *documented by its pages* under Events - each once, with the pages it's on: an almanac with a career in it shows each appointment and the page proving it. **Adding pages:** in edit mode, *Add pages* under *Parts* takes files - dropped or chosen - and makes each the next part, in name order (`scan_001`, `scan_002`, …), as a draft in your inbox. A page takes over who may see its whole, and for a document or book that it's a document - not its date or people: those are its own. A file that's in the archive already as a loose item becomes the part; one that's part of something else is only pointed out.

## Describing an item

In edit mode, on the item's page:

- **Name**, **description** and **date** - a date can be exact, *ca.*, *before* or *after*, or just a year. For a book, the date is when it was published. An item that documents an event and has no date or places yet gets *from the event* in edit mode: the event's date (with how sure it is) and its places, each to copy with one click - often the same, but an announcement comes days later and a certificate may come from another town, so it's never set by itself.
- **Kind** - photo, artwork, document, book, object, recording. Above the item's name, its kind and its type are links: *Book* opens all books, *Portrait* all portraits. A photo is *portrait* or *group* (posed), *candid* (not posed), or *historical*; hover over a button for its meaning. An **artwork** is made by hand - a painting, drawing, miniature, silhouette, engraving - and is a picture like a photo: the same kinds (*kind of picture*), a painted portrait suggests *subject*, it can be someone's portrait. Its date, creator and source are the original's, also when the file is a photo of it; how it's made (pencil, oil) goes in its name or description. An **object** is a thing kept: a medal, a ring, a family crest.
- **Who is where** on a photo: a frame around each person whose place is known - their name on hover, a question mark when only possibly depicted; hovering their card under People lights up their frame. Off by default - frames cover the photo - *who is where* under it shows them, *the photo only* hides them again (remembered). The frames started from the portrait crops, and a new portrait crop gives the person one. In edit mode, under the photo, everyone depicted, possibly depicted or without a role yet has **point out**: drag a frame around them - or click a spot - and it's saved; *redraw* draws it again, *remove* takes it away. On a photo or an artwork the *subject* is pointed out too - a portrait's sitter is in it. A creator, addressee or owner isn't, nor a subject on a document (it's about them, not where they are): make them depicted first. Someone pointed out who has no portrait yet gets **use as portrait**: their face, cropped square with a little room around it - fine-tune it on their page.
- **People** on it - each with how, if you know: *subject* (it's about them - their record, their request), *creator* (wrote or made it - a photographer too), *addressee*, *depicted* (in it) or *possibly depicted* (you think so - an identification to confirm), *owner* (it was theirs), or *mentioned* (named in it without it being about them - a witness on a marriage record, a name in a clipping). In that order of weight: where several fit - a passport request with his photo - choose the first that does (subject). The item's kind **suggests** one, marked in the menu - a portrait: subject; a candid or group photo: depicted; an identity document or civil record: subject; correspondence (between two people, or a person and an organisation) none: its writer is the *creator*, who it's sent to the *addressee* - but never sets it; in edit mode a menu next to each person. Without a role they're simply linked. A book's authors have their own field. **Tags**, **places**, and the **events** it documents.
  **A person or their event?** A document that's evidence of a moment - a certificate, a marriage announcement, a passenger list - is linked to the **event** it documents, not to the people on it: the event brings it to each of their pages, under *related content* ("via marriage 1889"), and their own *Photos & documents* keeps meaning what's theirs. Link a **person** where it is theirs or says more than "they were there": a passport, a diploma, a letter they wrote or received, a photo of them - with the event too, if it documents one. *Housekeeping → people linked twice* lists the links that repeat an event's. **Make an event from this item** - under *Events*, in edit mode, on a dated item - does it in one go: the event starts on the item's date and with its name as the title, to rewrite, with the item as its proof and its places and people to tick. Ticked people without a role or as subject move from the item to the event; depicted, creator, addressee, owner, or pointed out on it: on the event and still on the item. The description stays with the item. On a page of a document, that page is the proof, with its own people.
  A tag has a page of its own with everything that carries it; in edit mode its name, description, the tag it sits under, who may see it and its status (publish a concept) can be changed there. A tag's visibility is its own: the tags under a private tag keep theirs, and to someone who may not see the parent, its children read as tags of their own - no name of the parent anywhere. A private set of tags above the published ones (what's published where, and when) stays your own administration. In edit mode, a tag's page says under its visibility how many tags under it more people may see - only said: wider may be meant. Links to the old name keep working.
- **Source** - where it came from: a person, an archive, a web address. A web address reads as the name of its site - *Delpher*, *Stadsarchief Rotterdam* - with the full address on hover and as the link; in edit mode the address itself. A site that isn't on the list of names (`SOURCE_NAMES` in `content/sources.py`) shows its address without `www.` (*example.com*): add a line there when one should read better. When other items have exactly the same source - two screenshots of one page, records from the same search - *n more from this source* below it opens the list of photos & documents narrowed to that source, shown as a chip above the list (× for all again; a search stays within it). Exactly the same text only: a web address that differs by one character is another source.
- **Thumbnail** - choose the part of the image shown in lists.
- **Portrait** - to make an image someone's avatar: point them out under it, then *use as portrait* (for someone without one yet); to change an existing portrait, the pencil on the avatar on their own page.

When it's complete, **publish** it - it leaves your inbox and is shared.

## Viewing

Click the image to open it full screen: **scroll** to move around, **pinch** (or Ctrl + scroll) to zoom - a sharper version loads as you zoom in. ‹ and › step through the pages. *Open original* shows the file itself.

A **PDF** opens in the browser's own viewer. In lists and on the dashboard it shows its first page as a thumbnail - made by the archive itself, nothing to add by hand; *Thumbnail* in edit mode chooses the part of that page shown, as for a photo.

## Favorites

Found something you really like? The **heart** on its page makes it one of your favorites; click it again to undo. Favorites are shared: the item shows how many people favorited it and who.

- **Your favorites** - *More* → **Your favorites**: everything you favorited, the most recent first.
- **Most favorited** - in a list of photos and documents, the ♥ sort puts what the family likes most on top. Cards show a heart with the count.
- Only a published item can be a favorite.

## Transcribing

A transcript makes a document readable and searchable. On a document or a book its place is always there; on a photo, an artwork, an object or a recording a transcript is the exception - the back of a photo, an inscription - so it shows once there is one, and in edit mode a quiet *+ transcript* sits under the description. **Transcribe** opens the image beside the text:

- Type what's written, or let **OCR** read the image first, then correct it.
- Use a **?** where you can't read something.
- Mark a transcript **incomplete** until it's done; translations sit next to the original.

Transcripts still to do or to check are listed under loose ends on the dashboard.


**As written.** A transcript is shown exactly as typed - every character, the line breaks of the original. A little Markdown helps without changing anything: `## ` before a line makes it a heading (a newspaper's headline), `**bold**` and `*italic*` copy what the original stresses - a ship's name, a heading in a list - a table can lay out a register, and a mention - `[the words in the text](person:…)` - links a name in it to that person. The asterisks must hug their words: an asterisk after a word, as a footnote mark (`echtg.*;`), stays an asterisk; `\*` is one too. Lists and other markup are left as typed: a numbered line in a register stays numbered as in the original. Text from OCR or Delpher is never Markdown: where it would become a heading or bold (`# 12`, `*Batavia*`), it arrives with a backslash (`\# 12`, `\*Batavia\*`) so it stays as read - take the backslash away if the original really has it.

**Mentioning who's in it.** Select the words that name someone - "Corry Bake" - and click **@ mention** above the text (or press Alt+M): the words stay exactly as written, and the list shows who they might be; choose, and the name links to that person. A bare `@` does nothing here - in a transcript only the document's own words name someone. The person's page then lists the item under *mentioned in*.