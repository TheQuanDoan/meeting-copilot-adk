resource "google_service_account" "copilot_runtime" {
  account_id   = "${var.service_name}-sa"
  display_name = "Meeting Copilot ADK Runtime Service Account"
  project      = var.project_id
}

locals {
  runtime_roles = toset([
    "roles/aiplatform.user",
    "roles/cloudtrace.agent",
    "roles/logging.logWriter",
    "roles/secretmanager.secretAccessor",
    "roles/dlp.user",
    "roles/cloudsql.client",
    "roles/storage.objectUser",
  ])
}

resource "google_project_iam_member" "copilot_runtime_roles" {
  for_each = local.runtime_roles
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.copilot_runtime.email}"
}
