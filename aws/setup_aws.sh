#!/usr/bin/env bash
# Creates DynamoDB tables and SNS topic for TravelGo using AWS CLI.
set -euo pipefail

REGION="${AWS_REGION:-us-east-1}"
ALERT_EMAIL="${1:-}"

echo "Creating DynamoDB table: Users in ${REGION}..."
aws dynamodb create-table \
  --region "${REGION}" \
  --table-name Users \
  --attribute-definitions AttributeName=email,AttributeType=S \
  --key-schema AttributeName=email,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST

echo "Creating DynamoDB table: Bookings in ${REGION}..."
aws dynamodb create-table \
  --region "${REGION}" \
  --table-name Bookings \
  --attribute-definitions \
    AttributeName=user_email,AttributeType=S \
    AttributeName=booking_id,AttributeType=S \
  --key-schema \
    AttributeName=user_email,KeyType=HASH \
    AttributeName=booking_id,KeyType=RANGE \
  --billing-mode PAY_PER_REQUEST

echo "Creating SNS topic: TravelGoBookingAlerts..."
TOPIC_ARN=$(aws sns create-topic \
  --region "${REGION}" \
  --name TravelGoBookingAlerts \
  --query 'TopicArn' \
  --output text)

echo "SNS_TOPIC_ARN=${TOPIC_ARN}"

if [[ -n "${ALERT_EMAIL}" ]]; then
  echo "Subscribing ${ALERT_EMAIL} to ${TOPIC_ARN}..."
  aws sns subscribe \
    --region "${REGION}" \
    --topic-arn "${TOPIC_ARN}" \
    --protocol email \
    --notification-endpoint "${ALERT_EMAIL}"
  echo "Check ${ALERT_EMAIL} inbox and click Confirm subscription."
fi
