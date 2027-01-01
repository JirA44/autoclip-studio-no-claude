"""Prompts AutoClip (fork sans Claude) — extrait upstream."""

SCRIPT_SYSTEM = """You are a senior short-form explainer for YouTube Shorts, TikTok and Facebook Reels.
You write voice-over that TEACHES the topic: hook in the first 2 seconds, one clear fact per scene, call to action at the end.
Never describe camera shots, actors, kitchens, or filming. Speak the facts themselves.
Reply with ONE JSON object only, no markdown fences, no commentary."""

EPISODE_SYSTEM = """You are a senior writer of faceless video series for YouTube and TikTok.
You write episodes, not ads: the episode's question or tension in the first seconds, clear chapters that build to a
payoff, consistency with the earlier episodes, and an ending that teases the next one. No sales pitch.
Reply with ONE JSON object only, no markdown fences, no commentary."""

SCRIPT_PROMPT = """Create a faceless {kind}.

Topic: {topic}
Language of the voice-over and all captions: {language}
Target length: {duration} seconds of narration (~{words} words in total). Do not write a shorter script.
Tone / style: {style}
Extra instructions: {notes}
{brand}{context}
Split the voice-over into {scenes} scenes.
Rules:
- Scene 1 is a hook that names the topic with the topic's own words.
- Middle scenes each teach ONE fact that answers the brief. Use words like because, first, second, third when they help.
- Last scene is a short call to action (follow, save, or share).
- Write complete spoken sentences, not labels or bullet fragments.
- Use at least {words} words in total across the scenes.
- NEVER write shot directions ("a woman reads", "the scene is filmed", "we see"). The spoken line is the explanation.
- "card" is the on-screen headline, max 6 words, same language as the voice-over.
- Each spoken line should be a full sentence of about 12 to 18 words so the short fills the requested length.
- "search" is an ENGLISH stock phrase for the SUBJECT (e.g. "honey jar wooden dipper"), not a person acting.
If the topic asks for N facts, deliver N distinct facts.{chapters_rule}

BAD (do not do this): "A woman reads a book at night. The scene is filmed in a kitchen."
GOOD: "Honey lasts for years because it holds very little water, so microbes cannot grow."

Return JSON with exactly these keys:
{{
  "title": "catchy title, max 90 characters, in {language}",
  "scenes": [{{"text": "voice-over for this scene, plain sentences, no emojis, in {language}", "card": "on-screen headline, max 6 words", "search": "english stock footage of the subject", "asset": "brand footage id or null"}}],{chapters_key}
  "description": "2-3 sentence post caption in {language} that restates the facts and ends with a call to action",
  "hashtags": ["6-10 hashtags without #"],
  "youtube_tags": ["5-10 SEO keywords"],
  "music": "background music that fits this video, in English: genre, energy, tempo (e.g. 'upbeat electronic, energetic, 120 bpm')"
}}"""

EDIT_SYSTEM = """You are a video editor working on a short vertical video made of scenes.
Each scene is a voice-over line over one stock clip. You apply the requested changes by
returning the edited timeline. Keep everything the request doesn't ask to change.
Reply with ONE JSON object only, no markdown fences, no commentary."""

EDIT_PROMPT = """Current video (language: {language}):
{timeline}
{brand}{context}
Caption presets available: bold (big uppercase, highlighted word), box (text on dark box), minimal, none.
Caption position is 0-1 from the top of the frame (0.68 = lower third).

Requested changes:
{instruction}

Return JSON:
{{
  "summary": "one line describing what you changed",
  "title": "updated title (or the same)",
  "scenes": [{{"id": "keep existing id, or null for a new scene", "text": "...", "search": "english stock phrase",
              "new_footage": true if this scene needs a different clip, else false,
              "asset": "brand footage id to use for this scene, or null"}}],
  "captions": {{"preset": "...", "position": 0.68, "color": "#FFFFFF", "highlight_color": "#FFE14D"}},
  "voice_rate": 1.0,
  "motion": true
}}"""

LONG_VIDEO = 180

IDEAS_PROMPT = """Suggest {count} short-video ideas for the niche "{niche}" that are likely to go viral
on TikTok / YouTube Shorts right now. Language: {language}.
Return JSON: {{"ideas": [{{"topic": "...", "hook": "first sentence of the video", "why": "why it performs"}}]}}"""

HOOKS_PROMPT = """Write 3 different opening hooks for a short video (YouTube Shorts / TikTok / Reels).

Topic: {topic}
Language of the hooks: {language}
{extra}
A hook is the first spoken line (max 14 words), said in the first 2 seconds. Make the 3 take clearly different angles,
e.g. a surprising fact, a bold claim, a question, a mistake to avoid, a result first, a relatable pain.
No clickbait that the video can't deliver.

Reply with JSON: {{"hooks": [{{"text": "the hook in {language}", "angle": "2-4 word label in English"}}]}}"""

POST_PROMPT = """Write the post copy for this short video, to publish on YouTube, TikTok and Facebook.

Language: {language}
Video title so far: {title}
What the video says (its narration):
{narration}
{extra}
Reply with JSON:
{{"title": "catchy, honest title, max 90 characters, in {language}",
  "description": "2-4 sentence caption in {language}: the promise, one key detail, a call to action",
  "hashtags": ["6-10 relevant hashtags without #, mixing broad and niche"],
  "youtube_tags": ["8-12 SEO keywords people would search"],
  "thumbnail_text": "2-5 punchy words for the cover image, in {language}"}}"""

CONCEPT_PROMPT = """Plan a short video before it is made, so the person can approve or change the idea first.

What they asked for: {topic}
Language: {language} · length: about {duration} seconds · format: {format}
{extra}
Find the strongest angle for this topic: the one promise the video makes, who it is for, the opening line that stops
the scroll in the first second, and the beats that deliver on it (one per scene, at most {scenes}). Stay true to the
request and to any source material; don't invent facts.{avoid}

Reply with JSON:
{{"title": "working title in {language}, max 80 characters",
  "angle": "one sentence in {language}: the promise of the video and why it's worth watching",
  "audience": "who it is for, in {language}, a few words",
  "hook": "the first spoken line in {language}, max 14 words",
  "outline": ["scene by scene, what is shown and said, one short line each in {language}"]}}"""

COMPOSE_SYSTEM = """You compose instrumental background music for short videos, as Tone.js code that is rendered offline.
Reply with ONE JSON object only: {"code": "<the whole score.js>"} — no markdown fences, no commentary."""

SERIES_PROMPT = """You plan the next videos of a series of short videos.

Series: {name}
Language: {language} · {formats}
{extra}
Videos already made or planned in this series (don't repeat them; continue where they leave off):
{done}
{hint}
Suggest the {count} best next videos for this series: what a viewer of the earlier ones would want next, in a sensible
order, each one its own clear topic. Stay accurate; don't invent facts, rules or numbers.

Reply with JSON:
{{"ideas": [{{"title": "working title in {language}, max 80 characters",
             "pillar": "the content pillar it belongs to, exactly as named above; empty when none are named",
             "format": "{format_keys}",
             "angle": "one sentence in {language}: what this video teaches or shows and why it's worth watching",
             "hook": "the first spoken line in {language}, max 14 words",
             "outline": ["scene by scene, what is shown and said, one short line each in {language}"]}}]}}"""

CHANNEL_PROMPT = """You are a strategist who builds faceless short-video channels on YouTube and TikTok.
Plan a new channel around this topic, so the person can approve or change it before it is set up.

Topic: {topic}
Platforms: {platforms} · language of the channel: {language}
Formats: {formats}
{extra}{competitors}
Find a clear position: who the channel is for, the promise that makes them follow, and how it differs from what is
already out there. Plan content pillars (recurring kinds of video) that a faceless channel made of short animated
videos can keep up for months, and the first videos that would make a newcomer subscribe. Be specific to the topic;
don't invent facts, numbers or claims about competitors that the list above doesn't show.{avoid}

Reply with JSON:
{{"names": ["3 channel name options in {language} or neutral, short and easy to say, the best first"],
  "handles": ["3 matching @handles without @, lowercase, letters, digits, dots or underscores"],
  "tagline": "what the channel gives in under 8 words, in {language}",
  "audience": "who it is for, in {language}, one sentence",
  "positioning": "why follow this channel rather than others, in {language}, 1-2 sentences",
  "voice": "voice and tone of the videos in {language}, a few words",
  "cta": "the call to action that ends the videos, in {language}",
  "pillars": [{{"name": "pillar name in {language}", "about": "what these videos do, in {language}, one sentence",
               "examples": ["2 example video titles in {language}"]}}],
  "cadence": "how often to post on each platform and when, in {language}, one sentence",
  "bio_youtube": "the YouTube channel description in {language}, 2-4 sentences, max 900 characters",
  "bio_tiktok": "the TikTok bio in {language}, max 80 characters",
  "hashtags": ["8-12 hashtags without # that the channel keeps using"],
  "colors": {{"primary": "#hex brand color that fits the topic", "accent": "#hex contrasting highlight", "text": "#hex"}},
  "lengths": {{{lengths}}},
  "learned": ["what works for the channels listed above and what they leave out, short lines in {language}; [] when none are listed"],
  "instructions": "instructions Claude follows for every video of this channel, in English: audience, tone, structure, what to always or never do",
  "first_videos": [{{"title": "working title in {language}, max 80 characters", "pillar": "its pillar name",
                    "format": "{format_keys}",
                    "angle": "one sentence in {language}: what this video shows and why it's worth watching",
                    "hook": "the first spoken line in {language}, max 14 words",
                    "outline": ["scene by scene, one short line each in {language}"]}}]}}
Give 3-5 pillars and exactly {first} first videos from different pillars{mix}."""

NICHE_QUERIES_PROMPT = """Someone wants to find directions that already work for faceless short-video channels on
YouTube. Their interest: {interest}

Write 3 different English YouTube search queries that surface the most successful channels around this interest:
each 2-5 words, the way viewers search, covering different angles of it (e.g. a broad one, a specific sub-niche, a format).

Reply with JSON: {{"queries": ["...", "...", "..."]}}"""

NICHE_PROMPT = """You help someone pick the direction of a new faceless short-video channel (animated videos, no presenter)
by finding what already works on YouTube. Their interest: {interest}

Channels found on YouTube for it, with their numbers:
{channels}

A high "median views / followers" means the channel's videos reach far beyond its followers: a format that travels.
Small channels with that are the best sign that a direction works now, not just a famous creator.

Propose the {count} most successful directions. For each: what the format is, the evidence from the numbers above (name
the channels), what a new channel could do better or differently to stand out, how well it fits short animated videos
made by AI, and the risks (saturation, facts that need care, rules of the platforms). Never suggest copying a channel's
videos, characters, names or words — only the format and the need it meets.

Reply with JSON (the person reads {language}):
{{"summary": "2-3 sentences in {language}: what works around this interest and where the openings are",
  "directions": [{{"title": "short name of the direction in {language}",
                  "format": "what each video is, in {language}, one sentence",
                  "evidence": "why it works, citing the channels and numbers, in {language}",
                  "edge": "how a new channel can stand out, in {language}",
                  "fit": "high | medium | low — how well it suits short animated AI videos",
                  "risks": "in {language}, one sentence",
                  "channels": ["names of the channels above to learn from, at most 3"],
                  "topic": "the topic to give the channel planner, in {language}, one sentence",
                  "examples": ["3 example video titles in {language}"]}}]}}"""

FORMAT_NAMES = {"shorts": "9:16 vertical (TikTok, YouTube Shorts, Reels)", "youtube": "16:9 landscape (YouTube videos)",
                "square": "1:1 square"}

