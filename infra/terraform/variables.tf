variable "region" {
  description = "The project's region. New-experience AWS accounts get one region per project, picked from the contact address (Japan: Sydney)."
  type        = string
  default     = "ap-southeast-2"
}

variable "environment" {
  type    = string
  default = "prod"
}

variable "app_instance_type" {
  description = "Free-plan accounts can only launch free-tier-eligible types (t4g.small, t3.small, ...)."
  type        = string
  default     = "t4g.small"
}

variable "db_instance_class" {
  description = "Free-plan accounts can only use db.t4g.micro or db.t3.micro."
  type        = string
  default     = "db.t4g.micro"
}

variable "db_allocated_storage_gb" {
  type    = number
  default = 20
}

variable "db_backup_retention_days" {
  description = "Automated backup retention. The free plan refuses more than 1 day; raise it after upgrading."
  type        = number
  default     = 1
}

variable "db_deletion_protection" {
  description = "Set to false only when tearing the environment down on purpose."
  type        = bool
  default     = true
}

variable "alert_email" {
  description = "Receives alarm and budget e-mails. The SNS subscription has to be confirmed from the inbox."
  type        = string
}

variable "monthly_budget_usd" {
  description = "Gross monthly spend (before credits) that triggers budget e-mails."
  type        = number
  default     = 45
}

variable "vapid_public_key" {
  description = "Web Push key pair from `python -m scripts.vapid_keys`. Empty disables Web Push."
  type        = string
  default     = ""
}

variable "vapid_private_key" {
  type      = string
  default   = ""
  sensitive = true
}

variable "vapid_subject" {
  description = "mailto: address or https URL where push services can reach the operator."
  type        = string
  default     = ""
}

variable "firebase_project_id" {
  description = "Firebase project whose Authentication sends phone verification SMS. Empty turns verification off."
  type        = string
  default     = ""
}
