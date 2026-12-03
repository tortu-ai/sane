# Tortu Socials — Initial Idea

## Overview

Tortu Socials is a tool for classifying, curating, and extracting content from social media accounts. It borrows from the pattern-matching and skills framework established in Tortu Skills, applying those patterns to social media data. The project workspace doubles as a git repo.

## Data Ingestion

The tool supports two modes of ingestion:

1. **API Connection** — Connect directly to social media platforms (Facebook, Twitter/X, etc.) to pull account data programmatically.
2. **Local Archive Processing** — Import and parse full account archives downloaded from each platform (e.g., Facebook's "Download Your Information" export, Twitter/X's data archive).

## Classification

Each post is fed into an LLM and classified along two dimensions:

- **Type** — The broad category of the post (e.g., Political, Friend, Work, Personal).
- **Subject Tags** — One or more topic tags (e.g., AI, Screenwriting, Bengals, Trump).

The classification process also identifies structural patterns within the data:

- **Threads** — Multi-post threads on Twitter/X or other platforms that support threaded content.
- **Long-Form Posts** — Essay-length posts on Facebook or similar platforms.

## Curation & Removal

Once classified, the data can be filtered by type and/or subject to identify posts for removal. For example, all posts classified as "Political" with the subject tag "Trump" could be targeted for deletion.

Removal is handled in one of two ways:

1. **API** — Programmatic deletion via the platform's API (preferred).
2. **RPA** — Robotic process automation as a fallback when API access is unavailable or insufficient.

## Content Extraction

Long-form content is extracted and saved as individual text files to serve as raw material for republishing on Substack, a blog, or other platforms:

- **Twitter/X Threads** — All posts in a thread are aggregated into a single document.
- **Facebook Essays** — Each long-form post is extracted into its own file.

These extracted documents form a content library that can be edited and repurposed independently of the original social media accounts.
