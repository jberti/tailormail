# Acceptance criteria: evidence

Every acceptance criterion of `.kiro/specs/i-want-to-build-a/requirements.md` with the automated test or the manual check that
covers it. **Auto** = automated test (`backend/tests`, `packages/api-client/src`, `web/src`, `mobile/__tests__`).
**Manual** = a check that needs real infrastructure (Docker, a VPS, real devices, a real LLM) and is listed in
`docs/operations.md` or `docs/mobile-checklist.md`. **Gap** = not verified yet, with the reason.

Last run: backend 239 tests (Anthropic and Gemini providers), API client 6, web 10, mobile 18, all passing; `ruff`, `mypy` and `tsc` clean;
`backend/scripts/smoke_local.py` passes (real API and worker processes, local SMTP, fake LLM).

## R1 Recipients
| Criterion | Evidence |
|---|---|
| 1.1 create with valid email, name, type | Auto `test_recipients.py::test_create_edit_delete_recipient` |
| 1.2 custom fields | Auto `test_create_edit_delete_recipient`, `test_csv_import_report_and_partial_success` |
| 1.3 CSV import report | Auto `test_csv_import_report_and_partial_success`; web `CSV import report` |
| 1.4 invalid or duplicate rows rejected, rest continues | Auto `test_csv_import_report_and_partial_success`, `test_csv_import_errors` |
| 1.5 edits and deletes do not alter sent emails | Auto `test_delete_keeps_message_history` (messages keep their own copy) |

## R2 Consent and unsubscribe
| Criterion | Evidence |
|---|---|
| 2.1 working unsubscribe link in every email | Auto `test_rendering.py::test_template_api` (frame must contain it), `test_sending.py` (headers), smoke script follows the link |
| 2.2 unsubscribe takes effect at once and excludes later sends | Auto `test_unsubscribe_requires_post_and_skips_pending`, `test_worker.py::test_unsubscribe_between_generation_and_sending`, `test_unsubscribe_after_approval_is_rechecked_at_send_time` |
| 2.3 import or edit never re-enables | Auto `test_csv_import_never_reactivates`, `test_status_is_not_writable_through_the_api` |
| 2.4 permanent bounce excludes recipient | Auto `test_sending.py::test_permanent_rejection_bounces_message_and_recipient`, `test_permanent_data_rejection_also_bounces` (synchronous only, see Known limits) |

## R3 Templates
| Criterion | Evidence |
|---|---|
| 3.1 HTML frame with slot, plain-text version | Auto `test_rendering.py` (`check_frame`, `test_render_fills_values_and_escapes_recipient_data`) |
| 3.2 placeholders and defaults | Auto `test_default_filter_and_missing_value_error` |
| 3.3 missing placeholder named in validation | Auto `test_validate_names_variable_and_where_it_is_missing`, `test_validate_endpoint_against_segment` |
| 3.4 preview without sending | Auto `test_preview.py::test_preview_returns_generated_email_and_stores_nothing` |

## R4 Weekly content
| Criterion | Evidence |
|---|---|
| 4.1 content per ISO week | Auto `test_campaigns.py::test_weekly_content_rules` |
| 4.2 run uses its week's content | Auto `test_worker.py::test_review_first_flow` (snapshot) |
| 4.3 reuse last content or skip and notify | Auto `test_resolve_content_cases`, `test_reuse_last_content`, `test_no_content_skips_the_run_and_notifies` |
| 4.4 editable until the run starts, then frozen | Auto `test_weekly_content_rules`, `test_content_editable_while_run_is_only_scheduled`, `test_content_editable_after_a_skipped_run` |

## R5 Segments
| Criterion | Evidence |
|---|---|
| 5.1 filter by type and custom field equality | Auto `test_segments_filter_and_exclusions` |
| 5.2 evaluated at run time, excludes unsubscribed and bounced | Auto `test_segments_filter_and_exclusions`, `test_worker.py` runs |

## R6 Campaigns and scheduling
| Criterion | Evidence |
|---|---|
| 6.1 template, segment, schedule | Auto `test_campaign_crud_and_validation` |
| 6.2 run starts at the scheduled time | Auto `test_repeated_ticks_create_exactly_one_run`; smoke script |
| 6.3 pause stops runs | Auto `test_paused_campaign_creates_no_run_and_resume_does_not_backfill`, `test_scheduled_run_of_a_campaign_paused_in_the_meantime_is_skipped` |
| 6.4 never two emails per recipient, campaign and week | Auto unique keys + `test_repeated_ticks_create_exactly_one_run`, `test_retry_failed_resends_only_the_failed_message`, `test_worker_crash_during_sending_never_sends_twice`, smoke "no duplicate sends" |
| 6.5 send test only to the given address | Auto `test_preview.py::test_send_test_goes_only_to_the_given_address` |
| 6.6 missed run within 24 h runs, later is "missed" | Auto `test_restart_within_24h_still_runs_but_after_24h_is_missed` |

## R7 Sending and delivery tracking
| Criterion | Evidence |
|---|---|
| 7.1 generated per recipient, rendered into the template | Auto `test_generate_pending_messages_stores_what_will_be_sent` |
| 7.2 one failure does not stop the others | Auto `test_one_recipient_with_a_missing_value_fails_alone`, `test_agent_failure_for_one_recipient_does_not_stop_the_run` |
| 7.3 retry 3 times with growing delay, then failed | Auto `test_temporary_errors_retry_with_backoff_then_fail`, `test_temporary_smtp_failure_is_retried_by_later_cycles_without_duplicates` |
| 7.4 per-message record | Auto `test_messages_are_delivered_with_headers_and_recorded` |
| 7.5 totals and failures per run | Auto `test_review_first_flow` (API), web `run review screen` |
| 7.6 SMTP password from the environment | Auto `test_password_comes_from_environment_not_database`; settings API has no password field |
| 7.7 configurable send rate | Auto `test_rate_limiter_is_applied_per_message`, `test_settings_api` |

## R8 Users, roles and access
| Criterion | Evidence |
|---|---|
| 8.1 two roles | Auto `test_permissions.py` |
| 8.2 web and API, sign-in required, unsubscribe public | Auto `test_unauthenticated_is_rejected[*]`, `test_auth.py` |
| 8.3 admin manages users; deactivation ends sessions | Auto `test_user_management_and_audit`, `test_deactivated_user_loses_access_at_once` |
| 8.4 admin-only functions | Auto `test_operator_gets_403_and_nothing_changes[*]`, `test_operator_cannot_set_approval_mode_admin_can`; web `hides admin pages from operators` |
| 8.5 operator functions | Auto `test_admin_is_not_forbidden[*]` and the feature tests above using operator tokens |
| 8.6 admin can do everything an operator can | Auto permission matrix (`BOTH` routes) |
| 8.7 forbidden calls change nothing | Auto `test_operator_gets_403_and_nothing_changes[*]` |
| 8.8 last admin protected | Auto `test_last_admin_cannot_be_removed`, `test_concurrent_demotion_keeps_one_admin` |
| 8.9 first admin from environment, password change forced | Auto `test_bootstrap_first_admin`, `test_change_password_flow_and_guard`; smoke script |
| 8.10 hashed passwords, audit log | Auto `test_password_is_hashed`, `test_user_management_and_audit` (no secrets in details) |

## R9 AI agent
| Criterion | Evidence |
|---|---|
| 9.1 agent configuration per campaign | Auto `test_campaign_crud_and_validation`, `test_agent.py::test_custom_instructions_replace_role_but_not_safety_rules` |
| 9.2 role, content and recipient data go to the agent | Auto `test_preview_returns_generated_email_and_stores_nothing`, `test_generate_pending_messages_stores_what_will_be_sent` |
| 9.3 token entered by admin, encrypted, never returned, not logged | Auto `test_credentials_flow_masked_and_encrypted`, `test_redaction_masks_sensitive_keys`, smoke script log scan (no token in logs) |
| 9.4 verified when saved | Auto `test_invalid_token_is_not_saved_and_provider_error_is_shown`; Gemini: `test_gemini.py::test_verify_reads_the_model_without_generating`, `test_gemini_key_can_be_saved_through_the_api` |
| 9.5 missing or invalid credentials: nothing sent | Auto `test_invalid_credentials_fail_the_run_before_any_message_exists`, `test_missing_credentials_fail_the_run` |
| 9.6 facts only from content and recipient; recipient data is data | Auto `test_recipient_data_never_enters_the_system_prompt` (prompt structure). **Gap:** how a real model obeys the rules needs a human review of real drafts (use "review first") |
| 9.7 approval modes | Auto `test_review_first_flow`, `test_auto_send_flow_in_one_cycle`, `test_operator_cannot_set_approval_mode_admin_can` |
| 9.8 preview | Auto `test_preview.py` |
| 9.9 3 attempts then record failure, no fallback text | Auto `test_three_failures_raise_generation_failed`, `test_agent_failure_for_one_recipient_does_not_stop_the_run` |
| 9.10 services profile and call to action as the only source of offers | Auto `test_system_prompt_contains_role_offering_cta_and_fixed_rules`. **Gap:** model behaviour, as in 9.6 |
| 9.11, 9.12, 9.13 opportunity, client versus prospect, no unsupported claims | Auto prompt tests only (rules are in the system prompt). **Gap:** real-model output quality, as in 9.6 |
| 9.14 generated text stored, call limits | Auto `test_generate_pending_messages_stores_what_will_be_sent`, `test_agent_call_cap`, `test_call_cap_counts_retries`, `test_rate_limiter_is_used_before_each_call` |

## R10 Mobile application
| Criterion | Evidence |
|---|---|
| 10.1 one codebase for Android and iOS | `mobile/` is one Expo project. **Manual:** builds with EAS (`docs/mobile-distribution.md`) and the device checklist |
| 10.2 same accounts, API and role checks | API client shared; server enforces roles (R8 tests) |
| 10.3 functions available on mobile | Auto draft approval, campaigns, offline tests; **Manual:** the remaining screens in `docs/mobile-checklist.md` |
| 10.4 push notifications | Auto backend `test_notifications.py` (targets, batching, invalid tokens), mobile `routeForNotification`. **Manual:** delivery on real devices |
| 10.5 secure storage, sign-out wipes local data | Auto mobile `token storage`, `sign-out`, `refresh refused` tests |
| 10.6 no agent token or SMTP credentials on the device | Auto mobile `scope.test.ts`; backend returns only the masked token |
| 10.7 web-only functions absent | Auto mobile `scope.test.ts` |
| 10.8 offline behaviour | Auto mobile `offline state` tests |
| 10.9 distribution to testers | Docs `docs/mobile-distribution.md`. **Manual:** not run (needs Expo and store accounts) |

## R11 Deployment on a VPS
| Criterion | Evidence |
|---|---|
| 11.1 one `docker compose up -d` | Files written (`docker-compose.yml`, Dockerfiles). **Gap:** not built or started here because Docker is not installed on this machine. Local substitute: `scripts/smoke_local.py` |
| 11.2 HTTPS on a domain, only 80 and 443 public | Caddyfile and compose published ports checked by script (only `caddy`). **Gap:** certificate issuance needs a real domain |
| 11.3 migrations run once before start | `migrate` service with `service_completed_successfully`; Auto migration up/down test and the smoke script runs `alembic upgrade head` |
| 11.4 stateless, auto-restart, health checks | Compose `restart`, `healthcheck`; `GET /healthz` auto-tested; worker health file. **Gap:** not exercised in Docker |
| 11.5 backup and restore | Auto `test_backup.py` (real dump, restore, retention, no partial files); docs/operations.md |
| 11.6 configuration from the environment, no secrets in images | Auto `test_file_secrets_are_read`, `test_missing_required_secret_fails`; secret scan clean (see below) |
| 11.7 same images on Kubernetes, example manifests | `deploy/k8s/*.yaml` parsed and checked for kind and names. **Gap:** `kubectl --dry-run` runs in CI only (no kubectl here) |
| 11.8 JSON logs without secrets | Auto `test_redaction_masks_sensitive_keys`; smoke log scan found no token, password or email body |
| 11.9 mobile uses the HTTPS API address from the build | `app.config.ts` / `eas.json` |

## Security pass (task 15.2)
- Repository scan (`grep` for key formats and quoted credentials in app, deploy and config files): only fake test tokens in
  `backend/scripts/smoke_local.py` and `replace-me` placeholders in `deploy/k8s/02-secret.example.yaml`.
- Full local run (`smoke_local.py`): the log contains none of the agent token, passwords, signing keys or email text.
- Compose publishes only `caddy` ports 80 and 443; `db` has no published port (`docker-compose.dev.yml` binds Postgres to
  127.0.0.1 for development only).
- Admin-only endpoints return 403 for operators: `test_permissions.py` covers every route; a route missing from its table fails
  the suite.
- **Not done:** image scan (needs Docker) and a check from outside the host that port 5432 is closed (needs the VPS).
