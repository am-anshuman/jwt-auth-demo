import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { HttpClient } from '@angular/common/http';
import { Router } from '@angular/router';
import { AuthService } from '../auth.service';
import { environment } from '../../environments/environment';

interface UserOut {
  id: string;
  username: string;
  email: string;
}

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div style="padding: 2rem; font-family: system-ui, sans-serif;">
      <h1>Dashboard</h1>
      <p *ngIf="user">Welcome, {{ user.username }} ({{ user.email }})</p>
      <button (click)="logout()">Log out</button>
    </div>
  `,
})
export class DashboardComponent implements OnInit {
  user: UserOut | null = null;

  constructor(
    private http: HttpClient,
    private authService: AuthService,
    private router: Router
  ) {}

  ngOnInit(): void {
    // The interceptor attaches the in-memory access token automatically.
    this.http.get<UserOut>(`${environment.apiUrl}/users/me`).subscribe({
      next: (res) => (this.user = res),
      error: () => this.logout(),
    });
  }

  logout(): void {
    this.authService.logout().subscribe(() => this.router.navigate(['/login']));
  }
}
