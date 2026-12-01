resource "aws_dynamodb_table" "links" {
  name                        = "${var.name}-links"
  billing_mode                = "PAY_PER_REQUEST"
  hash_key                    = "code"
  deletion_protection_enabled = var.deletion_protection

  attribute {
    name = "code"
    type = "S"
  }

  # Links created with ttl_days are removed by DynamoDB automatically.
  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }

  point_in_time_recovery {
    enabled = true
  }

  server_side_encryption {
    enabled = true
  }
}
