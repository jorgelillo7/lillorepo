# One alarm for the runs nobody watches: the morning digest not done by 07:30,
# or the quarter-hour kick-off tick answering an error. Both are log lines the
# api writes at ERROR (`digest_runs.OVERDUE_LOG`, `app._run_action`), matched
# here; the api also says the first one on Telegram, so the email is the copy
# that still arrives when Telegram is what broke.

resource "google_monitoring_notification_channel" "owner_email" {
  count = var.alert_email == "" ? 0 : 1

  project      = local.biwenger
  display_name = "Owner email"
  type         = "email"
  labels = {
    email_address = var.alert_email
  }
}

resource "google_monitoring_alert_policy" "biwenger_runs" {
  project      = local.biwenger
  display_name = "biwenger-api: late digest or failed kick-off tick"
  combiner     = "OR"

  conditions {
    display_name = "Digest overdue, or /lineups/kickoff failed"
    condition_matched_log {
      filter = <<-EOT
        resource.type="cloud_run_revision"
        resource.labels.service_name="biwenger-api"
        severity>=ERROR
        (jsonPayload.message="Daily digest overdue." OR jsonPayload.message="lineups.kickoff failed.")
      EOT
    }
  }

  alert_strategy {
    notification_rate_limit {
      period = "3600s"
    }
    auto_close = "86400s"
  }

  notification_channels = google_monitoring_notification_channel.owner_email[*].id

  documentation {
    mime_type = "text/markdown"
    content   = "See packages/biwenger_tools/OPERATIONS.md, \"When the morning message does not arrive\"."
  }
}
