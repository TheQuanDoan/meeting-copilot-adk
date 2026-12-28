resource "google_secret_manager_secret" "session_db_url" {
  project   = var.project_id
  secret_id = "${var.service_name}-session-db-url"

  replication {
    auto {}
  }

  depends_on = [google_project_service.required_apis]
}

resource "google_secret_manager_secret" "gemini_api_key" {
  project   = var.project_id
  secret_id = "${var.service_name}-gemini-api-key"

  replication {
    auto {}
  }

  depends_on = [google_project_service.required_apis]
}
