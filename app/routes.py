import hashlib
import secrets
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from .db import get_db
from .logging_utils import get_logger, log_event
from .models import Like, Post, Profile, User


router = APIRouter()


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/login")
logger = get_logger("microblog.api")


# ---------------------------------------------------------------------------
# Utility functions
# ---------------------------------------------------------------------------


def _hash_password(password: str) -> str:
	return hashlib.sha256(password.encode("utf-8")).hexdigest()


def _verify_password(password: str, password_hash: str) -> bool:
	return _hash_password(password) == password_hash


def _generate_token() -> str:
	return secrets.token_hex(32)


def get_current_user(
	token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:
	if not token:
		raise HTTPException(
			status_code=status.HTTP_401_UNAUTHORIZED,
			detail="Not authenticated",
			headers={"WWW-Authenticate": "Bearer"},
		)

	user = db.query(User).filter(User.auth_token == token).first()
	if not user:
		raise HTTPException(
			status_code=status.HTTP_401_UNAUTHORIZED,
			detail="Invalid authentication credentials",
			headers={"WWW-Authenticate": "Bearer"},
		)
	return user


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class UserSignupRequest(BaseModel):
	username: str = Field(..., min_length=3, max_length=50)
	password: str = Field(..., min_length=6, max_length=128)
	email: Optional[EmailStr] = None
	display_name: str = Field(..., min_length=1, max_length=100)
	bio: Optional[str] = Field(None, max_length=280)


class UserLoginRequest(BaseModel):
	username: str
	password: str


class TokenResponse(BaseModel):
	access_token: str
	token_type: str = "bearer"


class UserProfileResponse(BaseModel):
	username: str
	display_name: str
	bio: Optional[str]


class PostCreateRequest(BaseModel):
	content: str = Field(..., min_length=1, max_length=280)


class PostResponse(BaseModel):
	id: int
	author_username: str
	content: str
	created_at: str
	like_count: int
	is_reply: bool
	parent_id: Optional[int]

	class Config:
		from_attributes = True


class FeedResponse(BaseModel):
	posts: List[PostResponse]


class UserDetailResponse(BaseModel):
	username: str
	display_name: str
	bio: Optional[str]
	posts: List[PostResponse]


# ---------------------------------------------------------------------------
# Endpoint implementations
# ---------------------------------------------------------------------------


@router.post("/signup", response_model=UserProfileResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: UserSignupRequest, db: Session = Depends(get_db)):
	existing_user = (
		db.query(User)
		.filter(
			(User.username == payload.username)
			| (User.email == payload.email if payload.email else False)
		)
		.first()
	)
	if existing_user:
		log_event(
			"signup_conflict",
			logger=logger,
			level=status.HTTP_400_BAD_REQUEST,  # logged as numeric, still useful
			username=payload.username,
			email=str(payload.email) if payload.email else None,
		)
		raise HTTPException(
			status_code=status.HTTP_400_BAD_REQUEST,
			detail="Username or email already registered",
		)

	user = User(
		username=payload.username,
		email=payload.email,
		password_hash=_hash_password(payload.password),
	)
	db.add(user)
	db.flush()  # assign user.id

	profile = Profile(
		user_id=user.id,
		display_name=payload.display_name,
		bio=payload.bio,
	)
	db.add(profile)
	db.commit()
	db.refresh(user)
	db.refresh(profile)

	log_event(
		"user_signup",
		logger=logger,
		user_id=user.id,
		username=user.username,
	)

	return UserProfileResponse(
		username=user.username,
		display_name=profile.display_name,
		bio=profile.bio,
	)


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLoginRequest, db: Session = Depends(get_db)):
	user = db.query(User).filter(User.username == payload.username).first()
	if not user or not _verify_password(payload.password, user.password_hash):
		log_event(
			"login_failed",
			logger=logger,
			username=payload.username,
		)
		raise HTTPException(
			status_code=status.HTTP_401_UNAUTHORIZED,
			detail="Incorrect username or password",
			headers={"WWW-Authenticate": "Bearer"},
		)

	token = _generate_token()
	user.auth_token = token
	db.add(user)
	db.commit()

	log_event(
		"login_success",
		logger=logger,
		user_id=user.id,
		username=user.username,
	)

	return TokenResponse(access_token=token)


@router.post("/posts", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
def create_post(
	payload: PostCreateRequest,
	current_user: User = Depends(get_current_user),
	db: Session = Depends(get_db),
):
	post = Post(user_id=current_user.id, content=payload.content)
	db.add(post)
	db.commit()
	db.refresh(post)

	like_count = db.query(Like).filter(Like.post_id == post.id).count()

	log_event(
		"create_post",
		logger=logger,
		user_id=current_user.id,
		username=current_user.username,
		post_id=post.id,
	)

	return PostResponse(
		id=post.id,
		author_username=current_user.username,
		content=post.content,
		created_at=post.created_at.isoformat() if post.created_at else "",
		like_count=like_count,
		is_reply=post.parent_id is not None,
		parent_id=post.parent_id,
	)


@router.post("/posts/{post_id}/like", status_code=status.HTTP_204_NO_CONTENT)
def like_post(
	post_id: int,
	current_user: User = Depends(get_current_user),
	db: Session = Depends(get_db),
):
	post = db.query(Post).filter(Post.id == post_id).first()
	if not post:
		log_event(
			"like_post_not_found",
			logger=logger,
			user_id=current_user.id,
			username=current_user.username,
			post_id=post_id,
		)
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")

	existing_like = (
		db.query(Like)
		.filter(Like.user_id == current_user.id, Like.post_id == post_id)
		.first()
	)
	if existing_like:
		return

	like = Like(user_id=current_user.id, post_id=post_id)
	db.add(like)
	db.commit()

	log_event(
		"like_post",
		logger=logger,
		user_id=current_user.id,
		username=current_user.username,
		post_id=post_id,
	)


@router.post("/posts/{post_id}/reply", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
def reply_to_post(
	post_id: int,
	payload: PostCreateRequest,
	current_user: User = Depends(get_current_user),
	db: Session = Depends(get_db),
):
	parent_post = db.query(Post).filter(Post.id == post_id).first()
	if not parent_post:
		log_event(
			"reply_post_not_found",
			logger=logger,
			user_id=current_user.id,
			username=current_user.username,
			post_id=post_id,
		)
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")

	if parent_post.parent_id is not None:
		log_event(
			"reply_depth_exceeded",
			logger=logger,
			user_id=current_user.id,
			username=current_user.username,
			post_id=post_id,
		)
		raise HTTPException(
			status_code=status.HTTP_400_BAD_REQUEST,
			detail="Only one level of replies is allowed",
		)

	reply = Post(
		user_id=current_user.id,
		content=payload.content,
		parent_id=parent_post.id,
	)
	db.add(reply)
	db.commit()
	db.refresh(reply)

	like_count = db.query(Like).filter(Like.post_id == reply.id).count()

	log_event(
		"reply_post",
		logger=logger,
		user_id=current_user.id,
		username=current_user.username,
		post_id=reply.id,
		parent_id=post_id,
	)

	return PostResponse(
		id=reply.id,
		author_username=current_user.username,
		content=reply.content,
		created_at=reply.created_at.isoformat() if reply.created_at else "",
		like_count=like_count,
		is_reply=True,
		parent_id=reply.parent_id,
	)


@router.get("/feed", response_model=FeedResponse)
def get_global_feed(limit: int = 50, db: Session = Depends(get_db)):
	limit = min(max(limit, 1), 100)
	posts = (
		db.query(Post)
		.order_by(Post.created_at.desc())
		.limit(limit)
		.all()
	)

	responses: List[PostResponse] = []
	for post in posts:
		author = post.author
		like_count = db.query(Like).filter(Like.post_id == post.id).count()
		responses.append(
			PostResponse(
				id=post.id,
				author_username=author.username if author else "",
				content=post.content,
				created_at=post.created_at.isoformat() if post.created_at else "",
				like_count=like_count,
				is_reply=post.parent_id is not None,
				parent_id=post.parent_id,
			)
		)

	log_event("get_feed", logger=logger, limit=limit)

	return FeedResponse(posts=responses)


@router.get("/users/{username}", response_model=UserDetailResponse)
def get_user_profile(username: str, db: Session = Depends(get_db)):
	user = db.query(User).filter(User.username == username).first()
	if not user:
		log_event("profile_not_found", logger=logger, username=username)
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

	profile = user.profile

	posts = (
		db.query(Post)
		.filter(Post.user_id == user.id)
		.order_by(Post.created_at.desc())
		.all()
	)

	post_responses: List[PostResponse] = []
	for post in posts:
		like_count = db.query(Like).filter(Like.post_id == post.id).count()
		post_responses.append(
			PostResponse(
				id=post.id,
				author_username=user.username,
				content=post.content,
				created_at=post.created_at.isoformat() if post.created_at else "",
				like_count=like_count,
				is_reply=post.parent_id is not None,
				parent_id=post.parent_id,
			)
		)

	response = UserDetailResponse(
		username=user.username,
		display_name=profile.display_name if profile else user.username,
		bio=profile.bio if profile else None,
		posts=post_responses,
	)

	log_event(
		"view_profile",
		logger=logger,
		user_id=user.id,
		username=user.username,
	)

	return response

