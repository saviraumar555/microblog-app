from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import relationship

from .db import Base


class User(Base):
	__tablename__ = "users"

	id = Column(Integer, primary_key=True, index=True)
	username = Column(String(50), unique=True, index=True, nullable=False)
	email = Column(String(255), unique=True, index=True, nullable=True)
	password_hash = Column(String(255), nullable=False)
	auth_token = Column(String(128), unique=True, index=True, nullable=True)
	created_at = Column(DateTime(timezone=True), server_default=func.now())

	profile = relationship("Profile", back_populates="user", uselist=False)
	posts = relationship("Post", back_populates="author", cascade="all, delete-orphan")
	likes = relationship("Like", back_populates="user", cascade="all, delete-orphan")


class Profile(Base):
	__tablename__ = "profiles"

	id = Column(Integer, primary_key=True, index=True)
	user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
	display_name = Column(String(100), nullable=False)
	bio = Column(String(280), nullable=True)
	created_at = Column(DateTime(timezone=True), server_default=func.now())

	user = relationship("User", back_populates="profile")


class Post(Base):
	__tablename__ = "posts"

	id = Column(Integer, primary_key=True, index=True)
	user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
	content = Column(String(280), nullable=False)
	created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
	parent_id = Column(Integer, ForeignKey("posts.id"), nullable=True, index=True)

	author = relationship("User", back_populates="posts")
	parent = relationship("Post", remote_side=[id], back_populates="replies")
	replies = relationship("Post", back_populates="parent", cascade="all, delete-orphan")
	likes = relationship("Like", back_populates="post", cascade="all, delete-orphan")


class Like(Base):
	__tablename__ = "likes"

	id = Column(Integer, primary_key=True, index=True)
	user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
	post_id = Column(Integer, ForeignKey("posts.id"), nullable=False, index=True)
	created_at = Column(DateTime(timezone=True), server_default=func.now())

	user = relationship("User", back_populates="likes")
	post = relationship("Post", back_populates="likes")

	__table_args__ = (
		UniqueConstraint("user_id", "post_id", name="uix_user_post_like"),
	)

