# Settings, composite indexes and single-field overrides. Documents are data,
# not infrastructure, and never appear here.
locals {
  firestore_projects = toset([local.biwenger, local.be_water])
}

resource "google_firestore_database" "default" {
  for_each = local.firestore_projects

  project                           = each.key
  name                              = "(default)"
  location_id                       = local.region
  type                              = "FIRESTORE_NATIVE"
  concurrency_mode                  = "PESSIMISTIC"
  app_engine_integration_mode       = "DISABLED"
  point_in_time_recovery_enablement = "POINT_IN_TIME_RECOVERY_DISABLED"
  delete_protection_state           = "DELETE_PROTECTION_ENABLED"
  deletion_policy                   = "ABANDON"

  lifecycle {
    prevent_destroy = true
  }
}

# A weekly backup of each database, kept four weeks. Point-in-time recovery
# stays off; a week's loss is acceptable, the season's record is not. Both
# databases are a few MB, so this costs well under a cent a month.
resource "google_firestore_backup_schedule" "weekly" {
  for_each = local.firestore_projects

  project   = each.key
  database  = google_firestore_database.default[each.key].name
  retention = "2419200s" # 28 days

  weekly_recurrence {
    day = "SUNDAY"
  }
}

# messages by category, newest first and oldest first (cursor pagination).
locals {
  messages_indexes = {
    by_categoria_fecha_desc = { id = "CICAgOjXh4EK", order = "DESCENDING" }
    by_categoria_fecha_asc  = { id = "CICAgJiUpoMK", order = "ASCENDING" }
  }
}

resource "google_firestore_index" "messages" {
  for_each = local.messages_indexes

  project     = local.biwenger
  database    = google_firestore_database.default[local.biwenger].name
  collection  = "messages"
  query_scope = "COLLECTION"

  fields {
    field_path = "categoria"
    order      = "ASCENDING"
  }
  fields {
    field_path = "fecha"
    order      = each.value.order
  }

  lifecycle {
    prevent_destroy = true
  }
}

# Fields exempt from single-field indexing (large or never queried), plus the
# TTLs on bids, price_snapshots, league_snapshots, market_snapshots and
# received_offers.expires_at.
locals {
  field_overrides = {
    "messages.contenido" = { project = local.biwenger, collection = "messages", field = "contenido", ttl = false }
    "entries.entry"      = { project = local.biwenger, collection = "entries", field = "entry", ttl = false }
    "bids.expires_at"    = { project = local.biwenger, collection = "bids", field = "expires_at", ttl = true }
    "water_revisions.previous" = {
      project = local.be_water, collection = "water_revisions", field = "previous", ttl = false
    }
    # The trader's daily price snapshots: a map of ~550 prices nobody queries,
    # deleted by `expires_at`, which the api stamps 400 days after their date.
    "price_snapshots.prices" = {
      project = local.biwenger, collection = "price_snapshots", field = "prices", ttl = false
    }
    "price_snapshots.expires_at" = {
      project = local.biwenger, collection = "price_snapshots", field = "expires_at", ttl = true
    }
    # Every manager's cash, squad and JP's word on every player each morning,
    # maps nobody queries, deleted 400 days after their date.
    "league_snapshots.cash" = {
      project = local.biwenger, collection = "league_snapshots", field = "cash", ttl = false
    }
    "league_snapshots.squads" = {
      project = local.biwenger, collection = "league_snapshots", field = "squads", ttl = false
    }
    "league_snapshots.jp" = {
      project = local.biwenger, collection = "league_snapshots", field = "jp", ttl = false
    }
    # The day's market and what auto-bid did with each listing, never queried.
    "market_snapshots.listings" = {
      project = local.biwenger, collection = "market_snapshots", field = "listings", ttl = false
    }
    "market_snapshots.outcomes" = {
      project = local.biwenger, collection = "market_snapshots", field = "outcomes", ttl = false
    }
    "market_snapshots.expires_at" = {
      project = local.biwenger, collection = "market_snapshots", field = "expires_at", ttl = true
    }
    "received_offers.expires_at" = {
      project = local.biwenger, collection = "received_offers", field = "expires_at", ttl = true
    }
    "league_snapshots.expires_at" = {
      project = local.biwenger, collection = "league_snapshots", field = "expires_at", ttl = true
    }
    # The projection ledger's Jornada Perfecta SF for every player (~550 keys),
    # read whole by a script, never queried.
    "proyecciones.league_jp" = {
      project = local.biwenger, collection = "proyecciones", field = "league_jp", ttl = false
    }
  }
}

resource "google_firestore_field" "override" {
  for_each = local.field_overrides

  project    = each.value.project
  database   = google_firestore_database.default[each.value.project].name
  collection = each.value.collection
  field      = each.value.field

  index_config {}

  dynamic "ttl_config" {
    for_each = each.value.ttl ? [1] : []
    content {}
  }
}
