---
mode: agent
description: Define the Zeitgeister data model and implement config loading/validation
---

# 01 — Data Model

> Implemented. Migration `0002` (see `02-media-scanning.md`) supersedes the `images` table and `image_id` columns described here; the README's "Database" section is current.

## sqlite built-in database

Use Sqlite as the built-in database. It is file-based, cross-platform, and requires no server. Access it with the `sqlite3` Python module or an ORM.

## 1. Config

Define a `Config` data model to represent the application configuration. Use Pydantic for data validation and type checking. The configuration should include fields such as `name`, `database_url`, and any other relevant settings. Implement loading the configuration from a YAML file and validating it using Pydantic.

Defaults should be to use the sqlite internal driver with a data directory at /data/db.

## 2. DAO

Define a `Gallery` data model to represent a gallery. Use Pydantic for data validation and type checking. The gallery should include fields such as `name`, `path`, `recursive`, and any other relevant settings. Implement loading the galleries from the configuration and validating them using Pydantic.

## 3. Top-level Database Tables

- `users` preloaded with user id `0` as 'anonymous' and user id `1` as 'admin'.  basic placeholder for future user management.  We will consider uid `1` as default user for corresponding image favoriting, gallery settings, etc.
- `galleries` - each row should correspond to a Gallery object, and this is driven by the `galleries` array in the config.yaml.  Each gallery should have a unique name, and the path should be validated to ensure it exists and is a directory.
- `images` - each row should correspond to an Image object, representing an image file within a gallery. Include fields such as `gallery_id`, `file_path`, `metadata`, and any other relevant settings.
- `image_labels` - each row should correspond to a relationship between an image and a label.  labels should also be indexed by owner images' sha256 hash.  This allows for a many-to-many relationship between images and labels, where each image can have multiple labels and each label can be associated with multiple images.  The `image_labels` table should include fields such as `image_id`, `label_id`, and any other relevant settings.
- `labels` - each row should correspond to a Label object, representing a label that can be associated with images. Include fields such as `name`, `description`, and any other relevant settings.
- `image_ratings` - each row should correspond to a Rating object, representing a rating given by a user to an image. Include fields such as `user_id`, `image_id`, `rating`, and any other relevant settings.  Same as `image_labels`, there should be a sha256 hash index on the image for quick lookups of ratings by image and persistence between images being moved or renamed.


## 4. Journaled database schema migrations

Implement journaled database schema migrations to track changes to the database schema over time. This allows for versioning of the schema and easy rollback in case of errors. Each migration should be recorded in a `migrations` table with fields such as `id`, `name`, `applied_at`, and any other relevant settings.

Database schema should be initially created with a `user_version` of 1.  Each migration should increment the `user_version` by 1, and the current `user_version` should be stored in the `migrations` table.

When the application starts, it should check the current `user_version` of the database and apply any pending migrations to bring the schema up to date.  Migrations should be applied in order, and any errors during migration should be logged and handled gracefully.
