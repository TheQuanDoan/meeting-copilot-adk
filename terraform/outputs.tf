output "cloud_run_service_url" {
  description = "HTTPS endpoint for the deployed Meeting Copilot Cloud Run service."
  value       = google_cloud_run_v2_service.copilot_service.uri
}

output "runtime_service_account_email" {
  description = "Least-privilege runtime service account email."
  value       = google_service_account.copilot_runtime.email
}

output "session_sql_connection_name" {
  description = "Cloud SQL instance connection name for DatabaseSessionService."
  value       = google_sql_database_instance.session_store.connection_name
}

output "artifacts_bucket_name" {
  description = "GCS bucket storing evaluation and run artifacts."
  value       = google_storage_bucket.copilot_artifacts.name
}
