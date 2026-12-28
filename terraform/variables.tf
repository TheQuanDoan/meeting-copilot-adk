variable "project_id" {
  description = "Google Cloud project ID for Meeting Copilot deployment."
  type        = string
}

variable "region" {
  description = "Google Cloud region for Cloud Run, Cloud SQL, and Vertex AI."
  type        = string
  default     = "us-central1"
}

variable "service_name" {
  description = "Name of the Cloud Run service and runtime service account."
  type        = string
  default     = "meeting-copilot-adk"
}

variable "container_image" {
  description = "Container image URI built by Cloud Build / Artifact Registry."
  type        = string
}

variable "allowed_recipient_domains" {
  description = "Comma-separated allow-list of email domains for recap drafts."
  type        = string
  default     = "acme-example.com,northstar-demo.org"
}
