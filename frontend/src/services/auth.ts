export interface AuthSession {
  token: string;
  email: string;
  mode: "cognito" | "local";
}

const STORAGE_KEY = "shaadi_auth_session";

const COGNITO_REGION = import.meta.env.VITE_COGNITO_REGION || "ap-southeast-2";
const COGNITO_CLIENT_ID = import.meta.env.VITE_COGNITO_CLIENT_ID || "";

export function isCognitoConfigured(): boolean {
  return Boolean(COGNITO_CLIENT_ID);
}

export function getSavedSession(): AuthSession | null {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    if (raw) {
      return JSON.parse(raw) as AuthSession;
    }
  } catch {
    // ignore storage errors
  }
  if (!isCognitoConfigured()) {
    return {
      token: "local:local-organizer",
      email: "organizer@local.dev",
      mode: "local",
    };
  }
  return null;
}

export function saveSession(session: AuthSession): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  } catch {
    // ignore
  }
}

export function clearSession(): void {
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // ignore
  }
}

async function callCognito(action: string, payload: Record<string, unknown>): Promise<Record<string, any>> {
  const res = await fetch(`https://cognito-idp.${COGNITO_REGION}.amazonaws.com/`, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-amz-json-1.1",
      "X-Amz-Target": `AWSCognitoIdentityProviderService.${action}`,
    },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.message || data.__type || "Cognito authentication error");
  }
  return data;
}

export async function signInOrganizer(email: string, password: string): Promise<AuthSession> {
  if (!isCognitoConfigured()) {
    const session: AuthSession = {
      token: "local:local-organizer",
      email: email || "organizer@local.dev",
      mode: "local",
    };
    saveSession(session);
    return session;
  }

  const data = await callCognito("InitiateAuth", {
    AuthFlow: "USER_PASSWORD_AUTH",
    ClientId: COGNITO_CLIENT_ID,
    AuthParameters: {
      USERNAME: email,
      PASSWORD: password,
    },
  });
  const idToken = data.AuthenticationResult?.IdToken;
  if (!idToken) {
    throw new Error("Cognito did not return an ID token.");
  }
  const session: AuthSession = { token: idToken, email, mode: "cognito" };
  saveSession(session);
  return session;
}

export async function signUpOrganizer(email: string, password: string): Promise<void> {
  if (!isCognitoConfigured()) {
    return;
  }
  await callCognito("SignUp", {
    ClientId: COGNITO_CLIENT_ID,
    Username: email,
    Password: password,
    UserAttributes: [{ Name: "email", Value: email }],
  });
}

export async function confirmSignUpOrganizer(email: string, code: string): Promise<void> {
  if (!isCognitoConfigured()) {
    return;
  }
  await callCognito("ConfirmSignUp", {
    ClientId: COGNITO_CLIENT_ID,
    Username: email,
    ConfirmationCode: code,
  });
}
