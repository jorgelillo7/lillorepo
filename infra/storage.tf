# Both buckets sit in us-central1 on purpose: Cloud Storage's 5 GB always-free
# tier only exists in US regions.
resource "google_storage_bucket" "biwenger" {
  project                     = local.biwenger
  name                        = "biwenger"
  location                    = "US-CENTRAL1"
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "inherited"

  soft_delete_policy {
    retention_duration_seconds = 604800
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "google_storage_bucket" "be_water_photos" {
  project                     = local.be_water
  name                        = "be-water-photos"
  location                    = "US-CENTRAL1"
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "inherited"

  soft_delete_policy {
    retention_duration_seconds = 604800
  }

  # The add page downloads the label reader's files (`reader/`) with a hash to
  # check, which a browser only does for an answer that allows its origin.
  cors {
    origin          = ["https://be-water-lzqhg7kcoa-no.a.run.app", "http://localhost:8080"]
    method          = ["GET"]
    response_header = ["Content-Type"]
    max_age_seconds = 86400
  }

  # Unreviewed uploads expire; approved photos live outside uploads/.
  lifecycle_rule {
    action {
      type = "Delete"
    }
    condition {
      age            = 30
      matches_prefix = ["uploads/"]
    }
  }

  lifecycle {
    prevent_destroy = true
  }
}

# Public read is granted through the legacy object-reader role. The legacy
# project-convenience roles and a league member's conditional upload grant on
# `biwenger` (special-tournaments/ only) are deliberately not managed here.
locals {
  bucket_iam = {
    for g in [
      { bucket = "biwenger", role = "roles/storage.legacyObjectReader", member = "allUsers" },
      { bucket = "biwenger", role = "roles/storage.objectUser", member = "serviceAccount:${local.sa.api}" },
      { bucket = "be-water-photos", role = "roles/storage.legacyObjectReader", member = "allUsers" },
      { bucket = "be-water-photos", role = "roles/storage.objectUser", member = "serviceAccount:${local.sa.be_water}" },
    ] : "b/${g.bucket} ${g.role} ${g.member}" => g
  }
}

resource "google_storage_bucket_iam_member" "this" {
  for_each = local.bucket_iam

  bucket = each.value.bucket
  role   = each.value.role
  member = each.value.member

  depends_on = [google_storage_bucket.biwenger, google_storage_bucket.be_water_photos]
}

# The draft skill's season folders: the owner's plan, what he drafted and his
# notes on the other managers. Never public — the `biwenger` bucket above
# serves the draft market CSV to everyone, so it cannot hold these.
resource "google_storage_bucket" "draft_private" {
  project                     = local.biwenger
  name                        = "biwenger-draft-private"
  location                    = "US-CENTRAL1"
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  # A sync that overwrote a season with a stale copy is undone from here.
  versioning {
    enabled = true
  }

  soft_delete_policy {
    retention_duration_seconds = 604800
  }

  lifecycle {
    prevent_destroy = true
  }
}
