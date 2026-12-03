# Durbar

Durbar is a class app for **Class 11 (Section A and Section B)**. It puts subject notes, chat, posts, mock tests and a Nepali (BS) class calendar in one app.

- **Platform:** Android, Kotlin, XML layouts with ViewBinding
- **Backend:** Firebase Auth, Firestore, Realtime Database, Cloud Messaging
- **File hosting:** imgbb (images) and Cloudinary (documents, videos)
- **Bottom tabs:** Home, Chat, Subject, Mock, Calendar
- **Package:** `com.doroi.plus2`

---

## Table of contents

1. [Roles and permissions](#1-roles-and-permissions)
2. [Limits and rules](#2-limits-and-rules)
3. [Sign up and login](#3-sign-up-and-login)
4. [App tour](#4-app-tour)
5. [How to upload notes](#5-how-to-upload-notes)
6. [How to add calendar events](#6-how-to-add-calendar-events)
7. [How to post](#7-how-to-post)
8. [How to comment](#8-how-to-comment)
9. [Mock tests](#9-mock-tests)
10. [Chat and groups](#10-chat-and-groups)
11. [Users screen](#11-users-screen)
12. [Profile, Account Center, Settings](#12-profile-account-center-settings)
13. [Notifications](#13-notifications)
14. [Updating the app](#14-updating-the-app)
15. [POV guides](#15-pov-guides)
16. [Troubleshooting](#16-troubleshooting)
17. [Admin guide](#17-admin-guide)
18. [Developer guide](#18-developer-guide)
19. [FAQ](#19-faq)

---

## 1. Roles and permissions

Every user has one role, stored in `users/{uid}.role`.

| Role | Who | Section | Has badge |
|---|---|---|---|
| `student` | Normal class member | A or B (one) | No |
| `captain` | Student leader | A or B (one) | Yes |
| `moderator` | Subject helper, tied to one `assignedSubject` | A or B (one) | Yes |
| `professor` | Teacher, joins by invite link | A, B or both | Yes |

There is also one **super admin** account. Its email is set in the code (see section 17).

### Permission matrix

| Action | Student | Captain | Moderator | Professor | Super admin |
|---|:-:|:-:|:-:|:-:|:-:|
| Read notes, units, PDFs | Yes | Yes | Yes | Yes | Yes |
| Create units | No | No | Own subject | All subjects | Yes |
| Add, edit, delete notes | No | No | Own subject | All subjects | Yes |
| Add, edit, delete mock questions | No | No | Own subject | Own subject | Yes |
| Add, edit, delete calendar events | No | Yes | No | Yes | No* |
| Create posts | Yes | Yes | Yes | Yes | Yes |
| Post to Everyone | Yes | Yes | Yes | Yes | Yes |
| Post to own section only | Yes | Yes | Yes | Yes | Yes |
| Post to Section A or B (either) | No | No | No | Yes | No |
| Edit own post (first 24 hours) | Yes | Yes | Yes | Yes | Yes |
| Delete own post | Yes | Yes | Yes | Yes | Yes |
| Comment (one per post) | Yes | Yes | Yes | Yes | Yes |
| Create a group chat | No | Yes | Yes | Yes | Yes |
| Invite Professor (Settings) | No | Yes | No | Yes | No* |
| Push an app update | No | No | No | No | Yes |
| Open Users list (Settings) | Yes | Yes | Yes | Yes | Yes |

\* Unless that account also has the matching role.

"Own subject" means the user's `assignedSubject` must match the subject name (case does not matter). A moderator with an empty `assignedSubject` cannot manage anything.

---

## 2. Limits and rules

### Content limits

| Item | Limit |
|---|---|
| Post text | 2000 characters |
| Photos per post | 8 |
| Photos per note | 6 |
| Photos per mock question | 4 |
| Options per mock question | 4 (A, B, C, D) |
| Calendar event details | 200 characters |
| Document file name | 150 characters (extra is cut) |
| Characters not allowed in a file name | `? & # \ % < >` |
| Phone number | exactly 10 digits, saved as +977 plus number |

### File size limits

| File | Max size | Notes |
|---|---|---|
| Image (post, note, event, question) | 10 MB | Resized to 1600 px, JPEG quality 80 |
| Profile picture | 5 MB | Resized to 800 px |
| Document (PDF, DOC, DOCX) | 10 MB | |
| Video | 100 MB | |

Accepted documents for notes: **PDF, DOC, DOCX**.

### Time rules

| Rule | Value |
|---|---|
| Edit a post | Within 24 hours of posting |
| Edit a chat message | Within 30 minutes |
| Delete a chat message | Within 24 hours |
| Chat messages older than | 24 hours are cleared from the chat list |
| Mock question time | 60 seconds each |

### Other rules

- One comment per user per post. You can edit or delete your own.
- Mock set size is 20 questions. Pass mark is 10 correct.
- Section posts are visible only to users in that section, and to the author.
- Only group members can add members to a group.
- Only the super admin can push an update.

---

## 3. Sign up and login

### 3.1 Student sign up

1. Open Durbar and go to the Welcome screen.
2. Continue with Google.
3. On Account Setup, fill in:
   - Profile picture (required)
   - Full name
   - Phone number (10 digits)
   - Gender
   - Class 11 and your Section, **A** or **B**
4. Save. You land on Home.

Your role starts as `student`. A captain or moderator role is given later by an admin (section 17).

### 3.2 Professor sign up

1. Get a Professor invite link from a captain or professor.
2. Open the link on your phone. It opens Durbar's account setup.
3. Continue with Google.
4. Fill in picture, name, phone and gender as above.
5. Choose your **subject** from the list.
6. Choose **Class 11 A, Class 11 B, or both**.
7. Save. Your role is `professor` and your subject is saved as `assignedSubject`.

If the link fails you will see "Invalid invite link" or "This invite link is invalid or expired". Ask for a new one.

### 3.3 Login

- Sign in with email and password, or continue with Google.
- If you signed in before on this phone, "Continue as (name)" appears.
- The first time after login, if your class or section is missing, the app sends you to class and section setup before you can use it.

### 3.4 Subjects in the app

Economic, Account, Computer Science, English, Nepali. The calendar also offers Social.

---

## 4. App tour

| Tab | What it does |
|---|---|
| Home | Class feed. Filter by author role with chips. Create posts. |
| Chat | One-to-one chats, groups, and AI chat. |
| Subject | Subjects, units and notes. |
| Mock | Practice sets for each subject. |
| Calendar | BS calendar with tests, exams, festivals, holidays and more. |

Tips:
- Swipe left or right to move between tabs.
- Tap any name or photo to open that person's profile.
- Use Settings, then Users, to find anybody in class.

---

## 5. How to upload notes

Who can do this: moderator (own subject), professor, super admin.

### 5.1 Create a unit

1. Open the **Subject** tab.
2. Tap your subject.
3. Open the menu in the top bar and choose **Create unit**.
4. Enter the unit name and confirm.

If you do not see the menu item, you are not allowed to manage this subject (see section 16).

### 5.2 Add a note

1. Subject tab, then your subject, then open a unit.
2. Tap the add button. It shows only if you can manage the subject.
3. On the **Add note** screen, fill in:

| Field | Required | Details |
|---|:-:|---|
| Note title | Yes | If empty, "Enter a title" appears |
| Description | No | "Write a description..." |
| Photos | No | Up to 6. The counter shows `0/6` |
| Document attachments | No | PDF, DOC or DOCX, up to 10 MB each |
| YouTube link | No | One or many links |

4. For photos, tap **Add photos** and choose from the gallery. Extra photos are skipped with "Only N more photo(s) allowed".
5. For documents, tap **Add document** and pick a file. Several can be added.
6. For YouTube links, paste them in the box. Separate several with spaces, commas or new lines. Every link must be valid or "Enter a valid YouTube link" appears. Videos are numbered in the order you enter them.
7. Tap **Save note**.
8. The screen shows a loading state while photos and files upload. Do not leave until you see **Note added**.

### 5.3 Edit or delete a note

1. Open the unit and find the note.
2. Open its options and choose edit. The same form opens with the old data.
3. Remove old photos, documents or links, or add new ones.
4. Tap **Save note**. You see **Note updated**.
5. To delete, use the delete option on the note and confirm.

### 5.4 What students see

- Notes list with title and attachments.
- Tap a note to open details, view photos, open PDFs in the PDF viewer, and play YouTube links.
- Students and captains get a notification when notes are added (section 13).

### 5.5 Tips for good notes

- Keep PDFs under 10 MB. Compress large scans first.
- Use simple file names without `? & # \ % < >`.
- One topic per note. Use units for chapters.
- Put the chapter number in the title so notes sort clearly.

---

## 6. How to add calendar events

Who can do this: **captain** and **professor**. Everyone else sees events but cannot add or change them. If anyone else tries, the app says "Only professors and captains can edit the calendar".

The calendar uses Bikram Sambat (BS) months: Baisakh, Jestha, Asadh, Shrawan, Bhadra, Ashwin, Kartik, Mangsir, Poush, Magh, Falgun, Chaitra. English dates are shown alongside.

### 6.1 Steps

1. Open the **Calendar** tab.
2. Tap the date you want.
3. Tap the add icon at the top. It shows only for captain and professor.
4. In **Add event**, choose the **type**.
5. Fill in the fields for that type (table below).
6. Tap **Save event**.

### 6.2 Event types and required fields

| Type | Required | Optional |
|---|---|---|
| Test | At least one subject | Title, details |
| Exam | At least one subject, starting time, ending time (must be after start) | Details |
| Festival | Title, photo | Details |
| National Day | Title, photo | Details |
| School Event | Title | Details, photo |
| Vacation | Title, From and To dates (end must not be before start) | Details |
| Holiday | Title | Details |

Error messages you may see:

| Message | Fix |
|---|---|
| Choose a subject | Select at least one subject for Test or Exam |
| Select the starting time | Pick a starting time |
| Select the ending time | Pick an ending time |
| Ending time must be after the starting time | Fix the times |
| Enter a title | Type a title |
| Upload a photo | Festival and National Day need a photo |
| End must be after the start | Fix the vacation range |
| Photo upload failed | Check internet and image size (max 10 MB), try again |
| Couldn't save | Check internet and try again |

### 6.3 How events are stored

- Normal events are saved per year in the `calendar` collection, one document per year.
- National Day events repeat every year and are saved in `calendar/national_day`.
- Vacation events keep a start and end date.

### 6.4 Edit or delete an event

1. Tap the event on the calendar.
2. In the detail dialog, captains and professors see edit and delete controls. Other users see a **Done** button.
3. Edit and save, or delete. You see **Event deleted**.

### 6.5 See all events

Use **See all** in the Calendar tab to list upcoming events.

---

## 7. How to post

Everyone can post.

1. Open **Home** and tap the create post button.
2. Type your text (up to 2000 characters).
3. Tap add photos. You can add up to 8. Only photos are allowed. Video and files are not.
4. Choose who can see it with the privacy pill:

| Your role | Choices |
|---|---|
| Student, captain, moderator | Everyone, or your own section (Class 11 A or B) |
| Professor | Everyone, Class 11 A, or Class 11 B |

5. Tap **Post**. You see **Posted**.

If the post is empty, the app says "Write something or add a photo".

Sharing into Durbar: when you share text or photos from another app, Durbar can open the create post screen with your text filled in. Text is cut to 2000 characters.

### Who sees a post

| Privacy | Visible to |
|---|---|
| Everyone | All users |
| Class 11 A or B | Users in that section, and the author |

### Edit a post

1. Tap the menu on your own post.
2. Tap **Edit**. This shows only for 24 hours after posting.
3. Change the text or photos and save. You see **Post updated**.

After 24 hours: "Posts can only be edited within 24 hours".

### Delete a post

1. Tap the menu on your own post.
2. Tap **Delete** and confirm. You see **Post deleted**.
3. Deleting cannot be undone.

### Other post options

Copy link, copy text, and share (for example to WhatsApp). The share link looks like `https://durbar-plus2.vercel.app/post/(postId)`.

### Likes

Tap the like button on a post. Tap again to remove it.

---

## 8. How to comment

1. Tap a post or its comment button to open the comment screen.
2. Write your comment in the box at the bottom.
3. Tap send.

Rules:
- **One comment per person per post.** After you comment, the input is replaced by a note saying you already commented.
- To change it, tap your comment and choose edit. A bar shows you are editing. Save to update. You see **Comment updated**.
- To remove it, tap your comment and choose delete. Confirm. You see **Comment deleted**. Then you can comment again.
- You cannot edit or delete other people's comments.
- Empty comments are rejected with "Write a comment".
- If you try twice at the same time: "You have already commented on this post".

---

## 9. Mock tests

### 9.1 Take a test (everyone)

1. Open the **Mock** tab and tap a subject.
2. Tap a set (Set 1, Set 2, and so on).
3. Read the instructions and tap **Start**.
4. Answer each question and tap **Next**. The last one says **Finish**.
5. See your result.

Rules shown on the start screen:
1. Each set has 20 questions from one subject.
2. Questions and options are shuffled every time.
3. You get 60 seconds per question.
4. When time ends, the question is skipped and the next opens.
5. You cannot go back to a previous question.
6. Each correct answer is 1 point. Wrong answers do not lose points.
7. You need at least **10 correct** to pass.
8. If you leave in the middle, you lose your progress.

The result screen shows **Passed** or **Failed**, your score out of 20, and counts of correct, wrong and skipped, with tips.

Message "This set isn't available yet" means the subject does not have enough questions for that set number. Set 1 needs 20 questions, Set 2 needs 40, and so on.

Good to know: each student's question order is saved on their own phone, so Set 1 can contain different questions for different students.

### 9.2 Add mock questions (moderator, professor, super admin)

1. Mock tab, then open your subject's sets.
2. Tap the add icon at the top.
3. Write the question.
4. Fill all **4 options**. If not: "Fill all 4 options".
5. Select the **right answer**. If not: "Select the right answer".
6. Add up to **4 photos** if needed.
7. Save. A toast confirms.

Only your assigned subject is allowed. Other messages:

| Message | Meaning |
|---|---|
| Only your subject's moderator or professor can manage questions | Your role is not allowed |
| No subject is assigned to your account | Ask an admin to set `assignedSubject` |
| You can only manage questions of your assigned subject | Wrong subject |

To edit or delete a question, open it in the list and use its options. You see **Question deleted** after deleting.

---

## 10. Chat and groups

### 10.1 One-to-one chat

1. Open the **Chat** tab and tap a person, or open their profile and tap **Message**.
2. Send text, photos, GIFs, documents, or use voice input.
3. Swipe a message to reply.
4. Long-press a message for actions such as forward, copy, delete and message info.
5. Use **Seen** info to see who has read a message.

Rules:
- Edit a message within 30 minutes.
- Delete a message within 24 hours.
- Messages older than 24 hours are cleared from the chat list.
- If voice input is not supported: "Voice input isn't available on this device".

### 10.2 Create a group

Allowed: captain, moderator, professor.

1. Chat tab, then create group.
2. Select members.
3. Tap **Create group**.
4. The group opens. The app gives it a random name first.

If a student tries: "You can't create groups".

### 10.3 Manage a group

| Action | Who |
|---|---|
| Add members | Any group member |
| Rename group, change photo | Admins and the creator |
| Make or remove admin | Admins, for other members (not the creator) |
| Mention a member with @ | Anyone in the group |

### 10.4 AI chat

Open the AI entry in the Chat tab to chat with the AI assistant.

---

## 11. Users screen

Settings, then **Users**.

- Dark list of every user with photo, name, role, section and badge.
- Chips: **All, Section A, Section B, Professor, Captain, Moderator**.
- A user in both sections appears under A and B.
- Search by name, email or role. Search and chips work together.
- Tap the cross to clear the search.
- The count at the top right shows how many users match.
- Tap a user to open their profile.
- Order: captains, moderators, professors, then students, each by name.

---

## 12. Profile, Account Center, Settings

### Profile

- Your own profile: change photo and banner, see your posts.
- Another user's profile: photo, banner, role badge, bio, posts that you are allowed to see, and a **Message** button.
- Tap the share icon to share `https://durbar-plus2.vercel.app/user/(uid)`.
- Tap a photo to view it full screen.

### Account Center

| Item | Notes |
|---|---|
| Bio | Update and save |
| Name | Update and save |
| Phone | 10 digits |
| Password | Create or change. Wrong old password: "Old password is incorrect" |
| Delete account | Asks for your password. "Incorrect password" if wrong |

### Settings

| Section | Items |
|---|---|
| Account Settings | Account Center, Website |
| Users | Users list |
| Invite and Share | Invite Professor (captain and professor only), Share app |
| Permissions | Package installer, Offline sync, Notification |
| App info | Check for update, App version |
| Log Out | Signs out of Durbar and Google |

### Invite a professor

1. Settings, then Invite and Share, then **Invite Professor**.
2. A link is created and the share sheet opens.
3. Send it to the professor.
4. Each link works for a professor signup and has a unique token.

If it fails: "Unable to create invite link. Try again" or the error from the server.

Students sign up on their own with Google. There is no student invite in Settings.

---

## 13. Notifications

Turn on **Settings, Permissions, Notification**, and allow notifications in phone settings.

Each user is subscribed to topics based on role and section:

| Topic | Who gets it |
|---|---|
| `posts_all` | Everyone |
| `app_update` | Everyone |
| `section_A`, `section_B` | Users in that section |
| `notes` | Students and captains |

Topics update automatically when your role or section changes.

---

## 14. Updating the app

1. Settings, then **Check for update**.
2. If a new version is found, you see "Update available" and the version name.
3. Tap **Download update**. The button shows progress.
4. When finished it says **Install update**. Tap it.
5. Allow **Package installer** when Android asks.

If you are already up to date: "You're already up to date".

---

## 15. POV guides

### 15.1 Student

1. Sign up with Google, set picture, name, phone, gender, section.
2. Read notes in the Subject tab. Open PDFs and YouTube links.
3. Practise sets in the Mock tab. Aim for 10 or more out of 20.
4. Check the Calendar for tests, exams and holidays.
5. Post doubts on Home. Choose Everyone or your section.
6. Comment once on a post. Edit it later if needed.
7. Chat with classmates and professors.
8. Use Settings, then Users to find people.
9. Keep Notification on to get notes and class alerts.

You cannot add notes, mock questions or calendar events. Ask your captain or professor.

### 15.2 Captain

Everything a student can do, plus:

1. **Calendar:** add Test, Exam, Festival, National Day, School Event, Vacation and Holiday events. Edit and delete them (section 6).
2. **Groups:** create groups, add members, manage admins (section 10).
3. **Invite professors** from Settings.
4. Your badge shows next to your name in posts, chats and Users.
5. You get notes notifications like students.

### 15.3 Moderator

Everything a student can do, plus control of one subject (`assignedSubject`):

1. Create units in your subject (section 5.1).
2. Add, edit and delete notes in your subject (section 5.2 and 5.3).
3. Add, edit and delete mock questions in your subject (section 9.2).
4. Create groups.
5. You cannot manage other subjects or the calendar.

### 15.4 Professor

1. Join with an invite link. Choose subject and sections.
2. Manage units and notes for **all** subjects.
3. Manage mock questions for **your own** subject.
4. Add and edit calendar events.
5. Post to Everyone, Class 11 A or Class 11 B.
6. Create groups and invite other professors.

### 15.5 Super admin

1. Everything a professor can do, in every subject.
2. Push app updates from the Update screen.
3. Manage roles in Firebase (section 17).

---

## 16. Troubleshooting

### Sign in and setup

| Problem | Fix |
|---|---|
| Google sign-in failed | Check internet. Add your SHA-1 and SHA-256 keys in Firebase, download a new `google-services.json`, rebuild. |
| "Google sign-in cancelled" | You closed the picker. Try again. |
| "Authentication failed. Please try again" | Retry. Check Auth providers are enabled in Firebase. |
| "Enter a valid email" / "Enter your password" | Fix the login fields. |
| "Please select a profile picture" | A picture is required at setup. |
| "Enter a valid 10-digit phone number" | Use exactly 10 digits, no spaces or +977. |
| "Select Class 11 A or Class 11 B" | Choose one section (professors may choose both). |
| "Choose your subject" | Professors must pick a subject. |
| "You already have an account" | Log in instead of using the invite. |
| Sent back to class and section setup | Your account needs `classLevel` 11 and a valid `section`. |

### Notes and mock

| Problem | Fix |
|---|---|
| No add button for notes or units | You can only manage notes in your `assignedSubject` (moderator). Ask an admin to set it. |
| "Enter a title" | Note title is required. |
| "Enter a valid YouTube link" | Use a full YouTube link. Separate several links with spaces or commas. |
| "You can only add up to 6 photos" | Remove a photo first. |
| "File is too large (max 10 MB)" | Compress the file. |
| "File is empty" | Choose a real file. |
| "Too many uploads, please try again later" | Wait a few minutes and retry. |
| "Photo upload failed" / "File upload failed" | Check internet, size and try again. |
| "Failed to save note" | Check internet and permissions. |
| "This set isn't available yet" | Add more questions. Each set needs 20 more. |
| "Couldn't load questions" | Check internet. |

### Calendar

| Problem | Fix |
|---|---|
| No add icon | Only captain and professor can add events. |
| "Calendar sync failed" | Check internet and that Firestore allows reading `calendar`. |
| "Couldn't save" | Check internet and database rules. |
| Event missing next year | Only National Day repeats yearly. Add other events again. |

### Posts and comments

| Problem | Fix |
|---|---|
| "Write something or add a photo" | Post cannot be empty. |
| "You can add up to 8 photos" | Remove one first. |
| "Only photos can be added to a post" | Videos and files are not allowed in posts. |
| "Posts can only be edited within 24 hours" | The edit window closed. Delete and post again. |
| "You have already commented on this post" | One comment per post. Edit your existing one. |
| "Not signed in" | Log in again. |
| Post not visible to someone | It may be section-only and they are in the other section. |

### Chat

| Problem | Fix |
|---|---|
| "You can't create groups" | Only captain, moderator and professor can. |
| "Only group members can add members" | Join the group first. |
| Old messages gone | Messages older than 24 hours are cleared. |
| Cannot edit a message | Edit window is 30 minutes. |

### Settings and updates

| Problem | Fix |
|---|---|
| Invite Professor missing | Only captain and professor see it. |
| "Unable to create invite link" | Check internet and Realtime Database rules for `invite/proflinks`. |
| "Download failed, try again" | Retry on a stable connection. |
| Update will not install | Turn on **Package installer** and allow installs from Durbar. |
| "App not installed" | Uninstall if the old build used a different signing key, then install. |
| "You are not authorized to push updates" | Only the super admin can. |

### Users screen

| Problem | Fix |
|---|---|
| Empty list | Check internet and that signed-in users can read `users`. |
| Missing from Section A or B | Their `section` is empty or not A or B. Fix in Firestore. |
| Badge not showing | Add the badge image URLs (section 17.3). |
| Search finds nothing | Clear the search and set the chip to All. |

### Notifications

| Problem | Fix |
|---|---|
| None arriving | Notification toggle on, phone permission on. |
| Delayed | Turn off battery optimisation for Durbar. |
| Missing section alerts | Check the user has a valid `section`. |
| Not getting notes alerts | Only students and captains get them. |

---

## 17. Admin guide

### 17.1 Change a user's role

1. Open Firebase Console, then Firestore, then `users`, then the user's document.
2. Edit these fields:

| Field | Values |
|---|---|
| `role` | `student`, `captain`, `moderator`, `professor` |
| `assignedSubject` | Exact subject name, for moderators and professors |
| `section` | `A`, `B`, or `A,B` (professors only) |
| `classLevel` | `11` |

3. Ask the user to reopen the app. Notification topics update on their own.

### 17.2 Make someone a moderator

1. Set `role` to `moderator`.
2. Set `assignedSubject` to one of: Economic, Account, Computer Science, English, Nepali.
3. Make sure `section` is A or B.

### 17.3 Role badges

Create one document in the `badge` collection with these fields. Each value is an image URL.

| Field | Shows on |
|---|---|
| `captain` | Captains |
| `moderator` | Moderators |
| `professor` | Professors |

### 17.4 Super admin emails

These are set in code. Change them before publishing your own build.

| Constant | File | Used for |
|---|---|---|
| `GROUP_ADMIN_EMAIL` | `core/util/Constants.kt` | Group admin identity |
| `SUPER_ALLOWED_EMAIL` | `data/model/UnitModel.kt` | Manage all notes, units, mock |
| `PUSH_UPDATE_ALLOWED_EMAIL` | `feature/update/UpdateActivity.kt` | Push app updates |

### 17.5 Push an app update

1. Build and sign the new APK. Increase `versionCode` and `versionName` in `app/build.gradle`.
2. Upload the APK to a download host.
3. Log in with the super admin account.
4. Settings, then Check for update, then the push update option.
5. Enter version code, version name, download link and what is new.
6. Confirm. You see "Update pushed successfully".
7. Users receive an `app_update` notification.

The update is saved in Realtime Database under `config/app_update`.

### 17.6 Manage invites

- Professor invites are stored under `invite/proflinks/(token)` in Realtime Database.
- A token is 6 digits followed by 2 random letters.
- Delete a token from the database to revoke a link.

### 17.7 Data access the app needs

Write your Firebase security rules to allow at least this. Test before publishing.

| Data | Read | Write |
|---|---|---|
| `users` | Signed-in users | Owner, and admins for role changes |
| `posts` | Signed-in users | Owner for create, edit, delete. Any signed-in user may write only their own entry in `comments` and `likes` |
| `groups` | Members | Creator, admins and members as described in section 10 |
| `units/(subject)/unitItems` | Signed-in users | Professors, moderators of that subject, super admin |
| `mocks` | Signed-in users | Professors, moderators of that subject, super admin |
| `calendar` | Signed-in users | Captains and professors |
| `badge` | Signed-in users | Admins only |
| Realtime `invite/proflinks` | Anyone with the token | Captains and professors |
| Realtime `config/app_update` | Signed-in users | Super admin |

Important: the app itself checks roles, but anyone can bypass the app. Put the same checks in your Firebase rules.

---

## 18. Developer guide

### 18.1 Requirements

- Android Studio, JDK 17
- compileSdk 34, targetSdk 34, minSdk 23
- A Firebase project with Auth (Google and Email/Password), Firestore, Realtime Database and Cloud Messaging

### 18.2 Setup

1. Clone and open the project in Android Studio.
2. Place `google-services.json` in `app/`.
3. For release builds, create `keystore.properties` in the project root:
   ```
   storeFile=your.jks
   storePassword=...
   keyAlias=...
   keyPassword=...
   ```
4. Sync Gradle and run.

### 18.3 Project structure

```
com.doroi.plus2
  core
    firebase      FirebaseUtils, ChatSender, NotifyClient, FcmTopicManager
    upload        UploadHelper
    util          Constants, DocumentUtils, link and emoji helpers
  data
    model         User, Post, Comment, Note, UnitModel, Group, Calendar, Mock
    repository    BadgeRepository, ChatSync, LocalChatStore, MockLocalStore
  feature
    account       AccountCenterActivity
    calendar      CalendarFragment, EventDetailDialog, SeeAllActivity
    chat          ChatFragment, ChatActivity, DetailActivity, markdown, AI
    home          HomeFragment
    mock          MockActivity, MockSetsActivity, TestActivity
    onboarding    WelcomeActivity, AccountSetupActivity
    post          PostActivity, PostAdapter, CommentActivity
    profile       ProfileActivity, UserProfileActivity
    settings      SettingsActivity, UsersActivity
    subjects      SubjectFragment, UnitActivity, NotesActivity, AddNotesActivity
    update        UpdateActivity, ApkDownloadService
  notifications   Post, message and worker notifications
  ui              Splash, Main, widgets
```

### 18.4 Firestore data model

| Path | Contents |
|---|---|
| `users/(uid)` | `uid, email, fullName, profileImageUrl, role, phone, gender, assignedSubject, classLevel, section, createdAt, bannerUrl, bio, chats, fcmTokens` |
| `posts/(postId)` | `postId, authorUid, text, photos[], createdAt, privacy, likes{uid:true}, comments{uid:{uid,text,createdAt}}` |
| `groups/(groupId)` | `groupId, name, profileUrl, uid[], admin[], createdBy, createdAt` |
| `units/(subjectKey)/unitItems/(unitId)` | `id, name, createdByRole, notes{noteId: Note}` |
| `units/.../notes` | `id, title, description, pdfs[], photos[], youtubeLinks[], createdBy, createdAt` |
| `mocks/(subject)` | Questions: `questionId, question, options[4], answerIndex, photos[], subject` |
| `calendar/(year)` | Events by month and day |
| `calendar/national_day` | Yearly repeating national days |
| `badge/(doc)` | `captain, moderator, professor` image URLs |

`privacy` values: `everyone`, or `section:A`, `section:B`, `section:A,B`.

Realtime Database:

| Path | Contents |
|---|---|
| `invite/proflinks/(token)` | `accessToken, createdAt, creatorUid` |
| `invite/studentlinks/(token)` | Old student invite tokens, no longer created from Settings |
| `config/app_update` | Version code, name, download link, what is new |

### 18.5 Uploads

All uploads go through `core/upload/UploadHelper.kt`:

| Function | Used for | Host |
|---|---|---|
| `uploadImage` | Posts, notes, events, mock photos | imgbb |
| `uploadProfileImage` | Profile pictures | imgbb |
| `uploadDocument`, `uploadPdf` | Note PDF, DOC, DOCX | Cloudinary |
| `uploadVideo` | Videos | Cloudinary |

Images are resized and compressed before upload. File size limits are in constants at the top of the file.

Security note: the image host key and Cloudinary presets are written in `UploadHelper.kt`. Anyone with the APK can read them. Move them to a server or to a protected config, rotate the current keys, and restrict upload presets in Cloudinary.

### 18.6 Users screen implementation

| File | Purpose |
|---|---|
| `feature/settings/UsersActivity.kt` | Loads users, chip filter, search, opens profile |
| `res/layout/activity_users.xml` | Dark layout with header, search bar, chips and list |
| `res/layout/item_users.xml` | User row with photo, name, badge, role, section |
| `res/drawable/bg_users_chip_on.xml` | Selected chip |
| `res/drawable/bg_users_chip_off.xml` | Unselected chip |
| `res/drawable/bg_users_search.xml` | Search bar background |
| `AndroidManifest.xml` | Registers `UsersActivity` |
| `feature/settings/SettingsActivity.kt` | Adds the Users row, removes Invite Student |
| `res/layout/activity_settings.xml` | Adds the Users section card |

Flow:
1. `UsersActivity` listens to `users` and sorts by role rank then name.
2. The selected chip and search text are applied together.
3. `BadgeRepository.bind` shows the role badge.
4. Tapping a row calls `UserProfileActivity.open(context, uid)`.

### 18.7 Key rules in code

| Rule | Where |
|---|---|
| Manage notes and units | `UnitModel.canManageSubject` |
| Manage mock questions | `UnitModel.canManageMockSubject` |
| Edit calendar | `CalendarPermission.canEdit` |
| Create groups | `GroupRules.canCreate` |
| Post visibility | `PostAudience.isVisible` |
| Sections | `ClassSection`, `SectionSet` |
| Mock set size and pass mark | `MockSetConfig` |
| Notification topics | `FcmTopicManager.desiredTopics` |
| Invite Professor visibility | `SettingsActivity.showProfessorInviteIfAllowed` |

### 18.8 Adding a new section or class

Edit `ClassSection.SECTIONS` and `DEFAULT_CLASS` in `data/model/Class.kt`. Then update chips in `activity_users.xml` and `UsersActivity.kt`, and the setup screens.

### 18.9 Adding a new subject

Add it to `Subjects.ALL` in `data/model/Subject.kt`. The calendar list adds Social on top of it.

---

## 19. FAQ

**Why can't I see an add button?**
Each add button is shown only to roles that may use it. See the matrix in section 1.

**Can I comment twice?**
No. Edit your comment, or delete it and write a new one.

**Why was my post not editable?**
Posts can be edited for 24 hours only.

**Why are my Set 1 questions different from a friend's?**
Question order is saved per student on their phone. Every set still has 20 questions from the subject.

**Why did old chats disappear?**
Messages older than 24 hours are cleared.

**How do I become a captain or moderator?**
Ask the super admin to change your role (section 17).

**How do I leave a group or delete my account?**
Use the group details screen. Delete your account in Account Center. It needs your password.

**Where do I report a bug?**
Send your role, the screen name, the exact message shown, and a screenshot to the class admin.