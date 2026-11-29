# Finding by taste

An app called MyTaste should know yours. This is a proposal for the part that does: MyTaste
learns from what a person saves, finishes, and replays, and finds what fits among everything
they can already play. It answers with a few picks and says why it chose each one.

**Nothing here is built.** The landing site's For you page (`site/`, `#for-you`) shows the
offer as people should meet it. This document starts from that offer and works backward to
what has to exist. It is a first cut for the owner to correct, not a reviewed plan; the open
questions are at the end.

## The offer

Six things, in the order the page tells them.

1. **Tonight.** Three picks, not a wall. Each one fits the person's taste and can be played now:
   on their services, in their folders, or in their game library. Optional choices narrow the
   picks: how much time there is, who else is watching, something new, a game instead.
2. **Every pick says why.** A pick names the things of the person's it comes from ("Because
   Arrival and Annihilation are in Sunday night sci-fi") and what they share. The person can
   answer: more like this, less like this, seen it.
3. **Fits this collection.** A collection suggests what belongs in it, in every kind of media:
   a film, a game, and an album for the same mood. One tap adds a suggestion.
4. **Your taste, written down.** A portrait of what the person likes: the genres, decades,
   people, and moods that keep turning up, for each kind of media and across them. It can be
   read, corrected ("not for me"), and exported inside a `.taste` file.
5. **Asking through an agent.** An AI agent can ask MyTaste for picks in the person's own words
   and get back things they can press play on.
6. **On their own machine.** The taste is worked out on the person's server from their own
   data. No promoted titles, no watch-time targets.

## What MyTaste already knows

| Signal | Where it is | What it says |
| --- | --- | --- |
| Saved to a collection | `saved_items`, `collection_entries` (order, time added) | The strongest explicit signal. A collection's name and description say what mood it is. |
| Finished, abandoned, rewatched | `playstate` (`watched`, `play_count`, `position`, `duration`) | Only for local files played in MyTaste. |
| Hours played, last played | `steam_account.owned` | Only for Steam, and only while the account is connected. |
| Facts about a film or series | `title_facts`: keywords, cast, directors, writers, runtime, language, countries; genres on catalog items | Read from TMDB once and kept, today for filtering. |
| Facts about an album | MusicBrainz genre tags with their votes, artist, year, type | In the shared music cache. |
| Facts about a game | Genres, developers, publisher, release date, store ratings | From Steam and the Microsoft Store. |
| What can be played | Subscriptions and region, storage libraries, Game Pass plan, Steam library | This is what makes a pick useful tonight. |

What it does not know:

- **What was watched on a streaming service.** MyTaste hands off to the service and sees
  nothing after that. Finishing a streamed title has to be said by the person ("Seen it").
- **What the person thinks of a title.** There are no personal ratings. This proposal does not
  add stars; it adds the three answers above.
- **What other people like.** One household is too few people to compare. Other people's taste
  can only arrive through a catalog's own "similar" lists.

## What has to be added

**Answers.** Per user: seen it, more like this, less like this, not for me (for a title, and
for a trait such as a genre). A new per-user table; every query uses `current_user_id()` like
the rest of storage.

**A taste profile.** Per user, for each kind of media and overall: a list of weighted traits
(genre, keyword, person, decade, length, language; game genres; music genres and artists),
each with its evidence, meaning the saved or played items it came from. Saves count most;
finishing and replaying add weight; abandoning early and "less like this" subtract; "not for
me" removes a trait. A library is hundreds of items, so the profile can be recomputed whenever
a save, an answer, or a play changes, without a queue.

**Candidates.** Where picks come from, cheapest first:

1. What is already known to be playable: titles in storage libraries, owned Steam games, the
   Game Pass list, saved albums.
2. TMDB discover on the person's services, asked with the profile's strongest traits. The
   client and `TitleFilters` already support keywords, people, and genres.
3. TMDB's own recommendations for the most telling saved titles, kept only where the person's
   services carry them. This is a new client call and the only place other people's taste
   comes in.
4. For games, the Steam and Game Pass collections MyTaste already reads, filtered by genre.
5. For music, albums by genre tag and by saved artists. What MusicBrainz and ListenBrainz
   allow here, within their request limits, still has to be researched.

**Scoring.** Overlap between a candidate's facts and the profile's traits, weighted by the
traits' weights. Then: a boost for being playable now, nothing already seen or marked not for
me, and a spread so that three picks are not three of the same thing. Tonight adds the chosen
limits (runtime, the people watching). No trained model: the scores must be explainable.

**Reasons.** Because a score is a sum over named traits, and each trait keeps its evidence,
the reason is the top traits and the person's items that carry them. The sentence on the page
is that list put into words.

**Per-collection suggestions.** The same machinery with a profile built from one collection's
items, and its name and description as extra hints.

**Links across media.** The least certain part: how a taste in films suggests a game or an
album. Two ways, in order of confidence:

- Explicit links: the soundtrack of a saved film, a game and the series made from it, the same
  composer. MusicBrainz relationships and Wikidata (already used to match Xbox and Steam games)
  can supply some of these.
- A small shared vocabulary of moods and themes that TMDB keywords, Steam genres, and
  MusicBrainz tags are each mapped onto by hand ("science fiction", "slow", "melancholy",
  "cosy"). Coarse, but explainable.

Anything cleverer waits until these two have been tried on real libraries.

**Agent access.** An interface an agent can call (an MCP server is the likely shape) with the
person's taste profile, their collections, a search of their library and services, picks for
given limits, and adding to a collection. MyTaste returns structured answers; understanding
the sentence stays with the agent. It needs per-user access tokens, which accounts do not
have yet.

**Privacy.** Everything above is computed locally. The outbound requests are the same catalog
requests browsing already makes, so a catalog sees which traits and titles were asked about,
as it does today. Nothing about the person is sent to be profiled.

## Order of work

Each step is useful on its own and would ship as its own pull request.

1. **Answers and the portrait.** "Seen it" and "not for me", the taste profile, and a page that
   shows it with its evidence. This makes the signal visible and correctable before anything
   is recommended from it. The profile is added to `.taste` exports as an extension.
2. **For you, for films and series.** Candidates 1 to 3, scoring, and reasons, shown as a For
   you collection that sorts, filters, and groups like any other, and as "Because you saved"
   on a title's page.
3. **Tonight.** Three picks with the time and people choices.
4. **Fits this collection.**
5. **Games, then music, then links across media.**
6. **Agent access.**

Tests would use recorded catalog responses and small made-up libraries, never live services,
as the existing tests do.

## Open questions

1. **The name.** The page says "For you". Is that the name in the app too?
2. **Stars.** This proposal has no personal ratings, only saves and the three answers. Is that
   right?
3. **Together.** Should the first Tonight already pick for two profiles at once, or is that
   later?
4. **TMDB's terms.** Whether its recommendations may be used and stored this way, and whether
   deriving a profile from its keywords is within its terms, has to be checked before step 2.
5. **Where it lives.** A tab beside All, Movies, Series, Games, and Music; a collection in the
   collection bar; or the home page itself?
6. **Hosted MyTaste.** Self-hosted, the taste never leaves the machine. What the promise is
   for hosted accounts needs its own answer.
