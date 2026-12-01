# API reference
All endpoints return JSON `{success, ...}` (errors: `{success:false, error, reply}`) unless noted.
Authenticated endpoints take `Authorization: Bearer <token>` (the legacy web UI also sends `token` in the JSON body / form).

## Auth
| Method | Path | Body | Notes |
|---|---|---|---|
| POST | `/auth/signup` | `email, password, username?` | Sends 6-digit code + link. No session until verified |
| POST | `/auth/verify-email` | `email, code` | Returns session `token` |
| GET | `/auth/verify-link?token=` | | Link from the e-mail; redirects to `/?verified=1` |
| POST | `/auth/resend` | `email, purpose?` | Always answers the same (no account enumeration). 60 s cooldown |
| POST | `/auth/login` | `identifier, password` | identifier = e-mail, username or access key. 403 + `needs_verification` if unverified |
| GET | `/auth/me` | | Profile, tier, usage |
| POST | `/auth/logout`, `/auth/logout-all` | | |
| POST | `/auth/forgot`, `/auth/reset` | `email` / `email, code, new_password` | Reset revokes all sessions |
| POST | `/auth/change-password` | `current_password, new_password` | |
| DELETE | `/auth/account` | `password` | Erases user + all data |

## Chat & conversations
| POST | `/chat` | `message, conversation_id?` | → `reply, conversation_id, images[], questions_remaining`. 402 + `paywall` when the daily quota is used |
| POST | `/chat/stream` | same | Server-Sent Events: `start, delta, tool, image, done, error`, then `[DONE]` |
| GET/POST | `/conversations` | | list / create |
| GET | `/conversations/latest`, `/conversations/<id>/messages` | | |
| PATCH/DELETE | `/conversations/<id>` | `title` | |
| POST | `/feedback` | `message_id, reaction, note` | |

## Memory & knowledge
| GET | `/memory?kind=&q=&limit=` | | list + stats |
| POST | `/memory/remember` | `content, kind?, importance?` | |
| POST | `/memory/recall` | `query, limit?` | semantic + keyword search |
| PATCH/DELETE | `/memory/<id>` | | |
| GET | `/memory/export` | | JSON download of everything |
| DELETE | `/memory?confirm=yes` | | erase memories, conversations, documents |
| POST | `/upload/document` | multipart `file` | PDF/DOCX/TXT/MD/CSV… → chunked, embedded, summarised |
| GET/DELETE | `/documents`, `/documents/<id>` | | |

## Media
| POST | `/generate-image` · `/image-studio/generate` | `prompt, size?, quality?` | → `url` |
| POST | `/image-studio/variations` | `prompt, count≤4` | |
| GET | `/image-studio/gallery` | | |
| POST | `/vision/analyze` · `/image-studio/analyze` | `image_base64, question?` | |
| POST | `/webcam/analyze` | `image_base64, mode, question?` | modes: describe, read, emotion, objects, security, gesture, scan, scene, custom |
| POST | `/tts` | `text, voice?, speed?` | → `audio/mpeg` |
| POST | `/sing` | `topic, style?` | → `audio/mpeg`, lyrics in `X-Lyrics` |
| POST | `/mission` | `goal` | runs in the background, appears as a conversation |
| GET | `/weather?city=` | | Open-Meteo, public |

## Billing
| GET | `/billing/plans` | | public |
| POST | `/billing/checkout` | `tier` (weekly/monthly/yearly) | → `authorization_url` |
| GET | `/billing/callback` | `reference` | browser return URL (verifies with Paystack) |
| POST | `/billing/webhook` | | Paystack → server, `x-paystack-signature` required |
| GET | `/billing/history` | | |

## System
`GET /healthz` · `GET /` (web app) · `GET /landing`
