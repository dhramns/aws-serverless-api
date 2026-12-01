variable "name" {
  description = "Prefix for every resource."
  type        = string
  default     = "url-shortener"
}

variable "region" {
  type    = string
  default = "eu-west-2"
}

variable "log_retention_days" {
  type    = number
  default = 30
}

variable "throttle_rate" {
  description = "Steady-state requests per second allowed by API Gateway."
  type        = number
  default     = 50
}

variable "throttle_burst" {
  type    = number
  default = 100
}

variable "cors_allow_origins" {
  type    = list(string)
  default = ["*"]
}

variable "alarm_emails" {
  type    = list(string)
  default = []
}

variable "deletion_protection" {
  description = "Protect the DynamoDB table from accidental deletion."
  type        = bool
  default     = true
}
