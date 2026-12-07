# What's new

## Calendar and posts with photos
- `get_calendar_events` and `get_national_days` now return each event's `photo_url` (the app's `photoUrl`) and the chat shows it as an image. Before, the photo was dropped.
- Events also come with ready `date_text` and `time_text`, so "what is on Kartik 25" or "when is Dashain" gives the right day.
- `get_posts` already returned photos; the prompt now tells the AI to show them for "latest post".

## Summaries
- Chat tool `summarize_note`: give a note id (or just a title/topic, it searches every subject by itself). Reads PDFs, note photos and (optionally) YouTube lectures and returns a short summary.
- Chat tool `summarize_youtube`: paste any YouTube link in the chat. Gemini watches the video and writes a short summary. Links in the message are detected automatically.
- Note ids are now included in `get_study_material` results.
- REST endpoints for app buttons:
  - `POST /summarize/note` body `{"note_id": "...", "include_videos": false}` (or `{"keyword": "unit 2 demand"}`)
  - `POST /summarize/youtube` body `{"url": "https://youtu.be/...", "focus": "optional"}`

## Syllabus books
New env vars: `ACCOUNT_BOOK_PDF`, `COMPUTER_BOOK_PDF`, `ECONOMICS_BOOK_PDF`, `SOCIAL_BOOK_PDF`, `NEPALI_BOOK_PDF`, `ENGLISH_BOOK_PDF`.
Tool `read_syllabus_book` answers in this order: book PDF, app notes PDFs, web pages, the AI's own knowledge.

## Add to Vercel
`bash scripts/set-vercel-env.sh .env` (after filling `.env`), then `vercel --prod`. Or add each name in Vercel, Project Settings, Environment Variables.
