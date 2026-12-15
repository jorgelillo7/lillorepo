# €1 monthly alerts at the billing-account level, one per kind of cost, so each mail
# names where the money went. The infrastructure one watches only the two system
# projects: deliberate Gemini spend has its own alerts and does not hide a real
# infrastructure cost. The Gemini ones keep mailing as a session grows (5, 10, 20 €).
locals {
  gemini_thresholds = [0.5, 1.0, 5.0, 10.0, 20.0]

  budgets = {
    account = {
      id           = "c2508ba2-92e4-4384-b0e3-450538bbb7f3"
      display_name = "infra (biwenger-tools, be-water-app): €1 alerta mensual"
      projects     = ["projects/${local.biwenger_number}", "projects/${local.be_water_number}"]
      thresholds   = [0.5, 0.9, 1.0, 1.5]
    }
    be_water = {
      id           = "b8fdf8a2-2043-428a-b53d-54d230459f89"
      display_name = "be-water: €1 alerta mensual"
      projects     = ["projects/${local.be_water_number}"]
      thresholds   = [0.5, 0.9, 1.0]
    }
    gemini_paid = {
      id           = "a53f6fb1-a8fe-4d83-97c9-531536ae6a5e"
      display_name = "gemini be-water: €1 alerta mensual"
      projects     = ["projects/685490759208"]
      thresholds   = local.gemini_thresholds
    }
    gemini_stories = {
      id           = null
      display_name = "gemini historias (lillo-historias): €1 alerta mensual"
      projects     = ["projects/156846134471"]
      thresholds   = local.gemini_thresholds
    }
    gemini_android = {
      id           = null
      display_name = "gemini android (lilloapps-play-publishing): €1 alerta mensual"
      projects     = ["projects/945284400792"]
      thresholds   = local.gemini_thresholds
    }
  }
}

resource "google_billing_budget" "this" {
  for_each = local.budgets
  provider = google.billing

  billing_account = var.billing_account
  display_name    = each.value.display_name

  amount {
    specified_amount {
      currency_code = "EUR"
      units         = "1"
    }
  }

  budget_filter {
    projects               = each.value.projects
    calendar_period        = "MONTH"
    credit_types_treatment = "INCLUDE_ALL_CREDITS"
  }

  dynamic "threshold_rules" {
    for_each = each.value.thresholds
    content {
      threshold_percent = threshold_rules.value
      spend_basis       = "CURRENT_SPEND"
    }
  }
}
