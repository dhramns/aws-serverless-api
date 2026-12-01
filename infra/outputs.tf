output "api_url" {
  description = "Base URL of the API."
  value       = aws_apigatewayv2_stage.default.invoke_url
}

output "table_name" {
  value = aws_dynamodb_table.links.name
}

output "function_name" {
  value = aws_lambda_function.api.function_name
}
