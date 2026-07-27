import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { BehaviorSubject, Observable, catchError, map, of, tap } from 'rxjs';
import { environment } from '../environments/environment';

interface AccessTokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly apiUrl = environment.apiUrl;

  // Held in memory only - never localStorage/sessionStorage - so a stored
  // value can't be read by an injected script. The refresh token never
  // touches JS at all: it lives in an httpOnly cookie the backend manages.
  private accessToken: string | null = null;
  private readonly loggedIn$ = new BehaviorSubject<boolean>(false);

  constructor(private http: HttpClient) {}

  login(username: string, password: string): Observable<AccessTokenResponse> {
    const body = new URLSearchParams();
    body.set('username', username);
    body.set('password', password);

    return this.http
      .post<AccessTokenResponse>(`${this.apiUrl}/auth/login`, body.toString(), {
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        withCredentials: true, // lets the browser store the refresh cookie
      })
      .pipe(tap((res) => this.setAccessToken(res.access_token)));
  }

  register(username: string, email: string, password: string): Observable<unknown> {
    return this.http.post(`${this.apiUrl}/auth/register`, { username, email, password });
  }

  /** Silently restores a session using the httpOnly refresh cookie. Call this
   * once at app startup, since the in-memory access token doesn't survive
   * a page reload but the refresh cookie does. */
  refresh(): Observable<boolean> {
    return this.http
      .post<AccessTokenResponse>(`${this.apiUrl}/auth/refresh`, {}, { withCredentials: true })
      .pipe(
        map((res) => {
          this.setAccessToken(res.access_token);
          return true;
        }),
        catchError(() => {
          this.clearAccessToken();
          return of(false);
        })
      );
  }

  logout(): Observable<unknown> {
    return this.http
      .post(`${this.apiUrl}/auth/logout`, {}, { withCredentials: true })
      .pipe(tap(() => this.clearAccessToken()));
  }

  setAccessToken(token: string): void {
    this.accessToken = token;
    this.loggedIn$.next(true);
  }

  clearAccessToken(): void {
    this.accessToken = null;
    this.loggedIn$.next(false);
  }

  getAccessToken(): string | null {
    return this.accessToken;
  }

  isLoggedIn(): boolean {
    return !!this.accessToken;
  }

  isLoggedIn$(): Observable<boolean> {
    return this.loggedIn$.asObservable();
  }
}
