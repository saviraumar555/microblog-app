import os
from typing import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db import Base, get_db
from main import app


TEST_DB_URL = "sqlite:///./test_microblog.db"


engine = create_engine(
	TEST_DB_URL,
	connect_args={"check_same_thread": False},
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db() -> Generator[Session, None, None]:
	db = TestingSessionLocal()
	try:
		yield db
	finally:
		db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def setup_database() -> Generator[None, None, None]:
	"""Recreate all tables for each test to ensure isolation."""

	Base.metadata.drop_all(bind=engine)
	Base.metadata.create_all(bind=engine)
	yield
	Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client() -> TestClient:
	return TestClient(app)


def signup_user(client: TestClient, username: str = "alice", password: str = "password123") -> None:
	response = client.post(
		"/signup",
		json={
			"username": username,
			"password": password,
			"email": f"{username}@example.com",
			"display_name": username.capitalize(),
			"bio": "Test user",
		},
	)
	assert response.status_code == 201


def login_user(client: TestClient, username: str = "alice", password: str = "password123") -> str:
	response = client.post(
		"/login",
		json={"username": username, "password": password},
	)
	assert response.status_code == 200
	data = response.json()
	assert "access_token" in data
	return data["access_token"]


def test_signup_success(client: TestClient) -> None:
	response = client.post(
		"/signup",
		json={
			"username": "alice",
			"password": "password123",
			"email": "alice@example.com",
			"display_name": "Alice",
			"bio": "Hello",
		},
	)
	assert response.status_code == 201
	data = response.json()
	assert data["username"] == "alice"
	assert data["display_name"] == "Alice"


def test_signup_duplicate_username_fails(client: TestClient) -> None:
	signup_user(client, username="alice")
	response = client.post(
		"/signup",
		json={
			"username": "alice",
			"password": "newpassword",
			"email": "different@example.com",
			"display_name": "Alice",
			"bio": "Duplicate",
		},
	)
	assert response.status_code == 400


def test_login_success_and_failure(client: TestClient) -> None:
	signup_user(client, username="alice", password="password123")

	# Successful login
	response_ok = client.post(
		"/login",
		json={"username": "alice", "password": "password123"},
	)
	assert response_ok.status_code == 200
	assert "access_token" in response_ok.json()

	# Failed login with wrong password
	response_bad = client.post(
		"/login",
		json={"username": "alice", "password": "wrong"},
	)
	assert response_bad.status_code == 401


def test_create_post(client: TestClient) -> None:
	signup_user(client, username="alice")
	token = login_user(client, username="alice")

	response = client.post(
		"/posts",
		json={"content": "Hello world"},
		headers={"Authorization": f"Bearer {token}"},
	)
	assert response.status_code == 201
	data = response.json()
	assert data["content"] == "Hello world"
	assert data["author_username"] == "alice"
	assert data["like_count"] == 0


def test_like_post_and_feed_reflects_like(client: TestClient) -> None:
	signup_user(client, username="alice")
	token = login_user(client, username="alice")

	# Create a post
	create_resp = client.post(
		"/posts",
		json={"content": "First post"},
		headers={"Authorization": f"Bearer {token}"},
	)
	assert create_resp.status_code == 201
	post_id = create_resp.json()["id"]

	# Like the post
	like_resp = client.post(
		f"/posts/{post_id}/like",
		headers={"Authorization": f"Bearer {token}"},
	)
	assert like_resp.status_code == 204

	# Liking again should be idempotent
	like_resp_2 = client.post(
		f"/posts/{post_id}/like",
		headers={"Authorization": f"Bearer {token}"},
	)
	assert like_resp_2.status_code == 204

	# Feed should show like_count == 1
	feed_resp = client.get("/feed")
	assert feed_resp.status_code == 200
	feed_data = feed_resp.json()["posts"]
	assert len(feed_data) == 1
	assert feed_data[0]["id"] == post_id
	assert feed_data[0]["like_count"] == 1


def test_feed_shows_multiple_posts(client: TestClient) -> None:
	signup_user(client, username="alice")
	token = login_user(client, username="alice")

	contents = ["First post", "Second post"]
	for text in contents:
		resp = client.post(
			"/posts",
			json={"content": text},
			headers={"Authorization": f"Bearer {token}"},
		)
		assert resp.status_code == 201

	feed_resp = client.get("/feed")
	assert feed_resp.status_code == 200
	feed_posts = feed_resp.json()["posts"]
	assert len(feed_posts) == 2
	returned_contents = {p["content"] for p in feed_posts}
	assert returned_contents == set(contents)

