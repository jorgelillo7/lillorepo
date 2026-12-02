# Only the APIs the system calls — Cloud Billing and Resource Manager for
# terraform-plan, whose calls bill to its own project. Defaults Google enables
# on every project (BigQuery, Dataplex, …) are left alone, and nothing is ever
# disabled by removing a line here.
locals {
  apis = {
    (local.biwenger) = [
      "artifactregistry.googleapis.com",
      "billingbudgets.googleapis.com",
      "cloudbilling.googleapis.com",
      "cloudresourcemanager.googleapis.com",
      "cloudscheduler.googleapis.com",
      "drive.googleapis.com",
      "firestore.googleapis.com",
      "iam.googleapis.com",
      "iamcredentials.googleapis.com",
      "logging.googleapis.com",
      "monitoring.googleapis.com",
      "run.googleapis.com",
      "secretmanager.googleapis.com",
      "sheets.googleapis.com",
      "storage.googleapis.com",
    ]
    (local.be_water) = [
      "artifactregistry.googleapis.com",
      "firestore.googleapis.com",
      "logging.googleapis.com",
      "run.googleapis.com",
      "secretmanager.googleapis.com",
      "storage.googleapis.com",
    ]
  }

  project_services = {
    for pair in flatten([
      for project, services in local.apis : [
        for service in services : { project = project, service = service }
      ]
    ]) : "${pair.project}/${pair.service}" => pair
  }
}

resource "google_project_service" "this" {
  for_each = local.project_services

  project            = each.value.project
  service            = each.value.service
  disable_on_destroy = false
}
