# Demo: a complete tour of the app

This page follows one person through the whole app: they sign up, analyze a video, read and download the report, organize their videos, and check what their analyses cost. Each step has a screenshot and says what to do and what to look at.

> **About the screenshots.** They come from the real web app (React frontend, December 2026), in a 1280 × 800 browser window unless noted. The API answers come from a demo account, so no OpenAI call was paid for these pictures. The report shown in full (*Teoria patente B | Lezione#1*) is a real report made by the app. The other videos in the history, the analysis in progress and the Analytics numbers are sample data.

## Contents

1. [Landing page](#1-landing-page)
2. [Sign up](#2-sign-up)
3. [Paste a link](#3-paste-a-link)
4. [Follow the analysis](#4-follow-the-analysis)
5. [When an analysis fails](#5-when-an-analysis-fails)
6. [Read the report](#6-read-the-report)
7. [Sections with timestamps](#7-sections-with-timestamps)
8. [Download the report](#8-download-the-report)
9. [The PDF](#9-the-pdf)
10. [History and search](#10-history-and-search)
11. [Actions on a video](#11-actions-on-a-video)
12. [Move a video to a project](#12-move-a-video-to-a-project)
13. [Rename a video](#13-rename-a-video)
14. [Project page](#14-project-page)
15. [Analytics](#15-analytics)
16. [Settings](#16-settings)
17. [Account menu](#17-account-menu)
18. [Dark theme and Italian interface](#18-dark-theme-and-italian-interface)
19. [On a phone](#19-on-a-phone)

---

## 1. Landing page

![Landing page: headline, sign-up buttons and an example report card](images/demo/01-landing.png)

A visitor who is not logged in sees what the app does: paste a link, get a report with an overview, key points, sections with clickable timestamps and conclusions, in Italian or English. The card on the right is an example of a report. At the top right: theme (moon icon), interface language (**IT** / **EN**), **Log in** and **Sign up**.

**Do:** click **Create a free account**.

## 2. Sign up

![Sign-up form with email, password and password confirmation](images/demo/02-sign-up.png)

The only fields are an email and a password, which must have at least 8 characters. The eye icon shows the password. Errors (an email already in use, passwords that do not match) appear under the field they belong to, in the language of the interface.

**Do:** fill in the form and press **Create account**. You are logged in at once and land on the home page.

## 3. Paste a link

![Home page with a YouTube link pasted, the recognized video and the language choice](images/demo/03-new-analysis.png)

The home page is where new analyses start.

- **YouTube link:** any single-video link works (`watch`, `youtu.be`, Shorts, ended live streams, up to 3 hours). As soon as the link is recognized, its thumbnail appears with "YouTube video recognized".
- **Summary language:** Italian or English, whatever the language of the video.
- **Quota:** the bar shows how many new analyses are left in the next 24 hours. Videos that anyone has already analyzed open at once and do not count.
- **Sidebar:** on the left, always visible: **New analysis**, **History**, **Analytics**, your **Projects** and your **Recent** videos.

**Do:** choose the language and press **Analyze**.

## 4. Follow the analysis

![Analysis page: video header, timeline of stages and parts summarized 3 of 5](images/demo/04-analysis-progress.png)

A video that has not been analyzed yet opens the analysis page, which shows the real progress, not an estimate:

- **Header:** title, channel, length and summary language of the video.
- **Timeline:** every stage the analysis really goes through (queue, video details, transcript, summary, saving), each with the time it took.
- **Long videos** (this one is almost 2 hours) are split into parts summarized in parallel: the bar fills as parts finish ("3 of 5 parts"), then the parts are joined. The browser tab shows the count too.
- At the top right, the total time so far. You can leave the page: the report will be in your history.

When the analysis is done, the report opens by itself. It usually takes 10 to 60 seconds.

## 5. When an analysis fails

![Failed analysis: the Transcript step is red, with the reason and a Try again button](images/demo/05-analysis-error.png)

If something goes wrong, the step where it stopped turns red and a plain explanation appears, here a video without subtitles. Other cases have their own messages too: private or removed video, video too long, YouTube limiting requests, a summary that failed. Nothing is ever a technical error page.

**Do:** **Try again**, or **Analyze another video**.

## 6. Read the report

![Report page: title, project link, actions, summary and the video player with table of contents](images/demo/06-report.png)

The report page:

- **Above the title:** the project the video belongs to (*Driving licence*), as a link.
- **Under the title:** channel, length, summary language and **Watch on YouTube**.
- **Actions:** **Copy summary (Markdown)**, **Download**, and the same video summarized in the other language (**Riassunto in italiano**).
- **Notice:** the subtitles were auto-generated, so there may be inaccuracies.
- **Summary:** a short overview of the whole video.
- **On the right:** the video player, which loads YouTube only when you click it, and the table of contents.

## 7. Sections with timestamps

![Key points and sections, each section with a timestamp button; the table of contents follows the reading](images/demo/07-report-sections.png)

Further down are the key points, then the **sections**, each with the moment of the video where it starts. Clicking a timestamp (for example **▶ 2:07**) plays the video from that moment in the player on the right. The table of contents stays visible and highlights where you are. The report ends with the conclusions.

## 8. Download the report

![Download menu open with PDF, Markdown and JSON](images/demo/08-download-menu.png)

**Download** saves the report as:

- **PDF**, ready to print or share;
- **Markdown**, for notes apps such as Obsidian or Notion;
- **JSON**, for programs.

## 9. The PDF

![First page of the PDF report: title, video data, summary and key points](images/demo/09-pdf.png)

The PDF has the same look as the report page: same fonts and colors, video data, summary, key points, then the sections. Timestamps are links to the video at that second, the PDF has bookmarks for its sections, and every page has a footer with the model used and the page number. This is page 1 of 2 of the real report.

## 10. History and search

![History filtered by "deep": two videos found](images/demo/10-history-search.png)

**History** lists every video you analyzed, newest first, with thumbnail, channel, summary language and date. The search box filters by name as you type. The search is part of the address, so it survives a reload and can be bookmarked.

## 11. Actions on a video

![Sidebar: pointing at a recent video shows pencil, folder and trash icons](images/demo/11-sidebar-actions.png)

Pointing at a video in **Recent** (or reaching it with Tab) shows three icons:

- **pencil:** rename the video;
- **folder:** move it to a project;
- **trash:** delete it from your history, after a confirmation.

On phones the icons are always visible.

## 12. Move a video to a project

![Folder menu: move to Driving licence or Machine learning, or create a new project](images/demo/12-move-to-project.png)

**Projects** are folders for your videos, like the projects of a chat app. The folder icon lists your projects, and the current one is checked. **New project…** creates a project and moves the video into it in one step. A video in a project also shows **Remove from the project**. A toast confirms the move, and the count next to the project grows.

## 13. Rename a video

![The video name in the sidebar becomes a text field with the new name](images/demo/13-rename.png)

The pencil turns the name into a field, right in the sidebar. **Enter** saves, **Escape** cancels, and an empty name brings back the YouTube title. The new name is only yours: other people who analyzed the same video still see its YouTube title, and so do the downloads.

## 14. Project page

![Project page "Machine learning" with its three videos and the actions next to each](images/demo/14-project.png)

Clicking a project in the sidebar opens its page with the project's videos. The pencil next to the name renames the project. Each video has the same three actions as in the sidebar. **Delete the project** asks for confirmation, and its videos stay in your history.

## 15. Analytics

*Window 1280 × 1040.*

![Analytics: four tiles, details row, chart of analyses per day with a tooltip, failures by reason and summary languages](images/demo/15-analytics.png)

**Analytics** shows what your own analyses did and cost. Nobody else sees them.

- **Period:** last 7, 30 or 90 days, or all time (top right).
- **Tiles:** videos analyzed (new and from the cache), real spending on the AI model, hours of video summarized, and money saved by the cache (reports that someone had already made cost nothing).
- **Details:** average time of a new analysis, tokens read and written.
- **Analyses per day:** new (green), from the cache (yellow) and failed (red). Pointing at a column shows that day's numbers. **Show as a table** lists the same data.
- **At the bottom:** why analyses failed, and the languages of your summaries.

## 16. Settings

*Window 1280 × 1110.*

![Settings: profile picture, password change, appearance and language](images/demo/16-settings.png)

**Settings** has three cards:

- **Profile:** a profile picture (PNG, JPEG, WebP or GIF, up to 5 MB, cropped to a square).
- **Password:** change it. You stay logged in here, and other devices are logged out.
- **Preferences:** theme (system, light, dark) and interface language, saved in the browser.

## 17. Account menu

![Account menu open: signed-in email, Settings, Dark mode switch, Language EN/IT, Log out](images/demo/17-account-menu.png)

The avatar at the top right opens the account menu. From there you can reach **Settings**, switch **Dark mode** and the interface **Language** without leaving the page, and **Log out**.

## 18. Dark theme and Italian interface

![Home page in the dark theme with the Italian interface](images/demo/18-dark-italian.png)

The same home page in the dark theme, with the interface in Italian: every text of the app is translated, and error messages come from the server in the same language. The language of a summary is chosen for each video and does not depend on the interface language.

## 19. On a phone

*Window 390 × 844 (iPhone size).*

<p>
  <img src="images/demo/19-phone-report.png" width="300" alt="Report page on a phone: title, actions and the video player stacked in one column">
  &nbsp;&nbsp;
  <img src="images/demo/20-phone-menu.png" width="300" alt="Phone menu open: the sidebar slides in from the left">
</p>

On a phone the report stacks into one column (title, actions, player, then the text), and the sidebar becomes a menu that slides in from the left (☰ button).

---

More details: [README](../README.md) (features, setup, API), [architecture](architecture.md), [database](database.md).
