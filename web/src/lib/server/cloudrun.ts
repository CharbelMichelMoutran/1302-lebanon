import "server-only";
import { getVercelOidcToken } from "@vercel/oidc";
import { ExternalAccountClient } from "google-auth-library";

// Starts one Cloud Run job execution for a segment. No Google key is stored anywhere:
// Vercel gives each function a short-lived OIDC token proving "I am this Vercel project",
// and Google's Workload Identity Federation trades it for a Google access token
// (impersonating a service account that may only run this job).
const PROJECT = process.env.GCP_PROJECT_ID;
const REGION = process.env.GCP_REGION ?? "europe-west3";
const JOB = process.env.GCP_JOB ?? "worker";

function googleAuth() {
  return ExternalAccountClient.fromJSON({
    type: "external_account",
    audience: `//iam.googleapis.com/projects/${process.env.GCP_PROJECT_NUMBER}/locations/global/workloadIdentityPools/${process.env.GCP_WIF_POOL}/providers/${process.env.GCP_WIF_PROVIDER}`,
    subject_token_type: "urn:ietf:params:oauth:token-type:jwt",
    token_url: "https://sts.googleapis.com/v1/token",
    service_account_impersonation_url: `https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/${process.env.GCP_SERVICE_ACCOUNT}:generateAccessToken`,
    // wrapped: google-auth passes its own context argument, which getVercelOidcToken would
    // misread as options and request a token for the wrong audience
    subject_token_supplier: { getSubjectToken: () => getVercelOidcToken() },
  })!;
}

export async function runWorker(segmentId: string): Promise<void> {
  if (!PROJECT) {
    console.warn(`GCP not configured; segment ${segmentId} not queued`);
    return;
  }
  const url = `https://run.googleapis.com/v2/projects/${PROJECT}/locations/${REGION}/jobs/${JOB}:run`;
  await googleAuth().request({
    url,
    method: "POST",
    data: { overrides: { containerOverrides: [{ env: [{ name: "SEGMENT_ID", value: segmentId }] }] } },
  });
}
