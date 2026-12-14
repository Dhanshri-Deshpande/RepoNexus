from sqlalchemy import Column, Integer, String, DateTime, JSON, ForeignKey, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from database import Base


class Repository(Base):
    __tablename__ = "repositories"

    id = Column(Integer, primary_key=True, index=True)
    github_url = Column(String, unique=True, index=True)
    project_name = Column(String, nullable=True)
    commit_hash = Column(String, nullable=True)
    status = Column(String, default="pending")
    health_report = Column(JSON, nullable=True)
    readme_content = Column(String, nullable=True)
    graph_data = Column(JSON, nullable=True)
    analysis_snapshot = Column(JSON, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )

    files = relationship("RepoFile", back_populates="repository", cascade="all, delete-orphan")
    endpoints = relationship("RepoEndpoint", back_populates="repository", cascade="all, delete-orphan")
    chat_messages = relationship("ChatMessage", back_populates="repository", cascade="all, delete-orphan")


class RepoFile(Base):
    __tablename__ = "repo_files"

    id = Column(Integer, primary_key=True, index=True)
    repo_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), index=True, nullable=False)
    file_path = Column(String, index=True, nullable=False)
    extension = Column(String, index=True, nullable=True)
    summary = Column(Text, nullable=True)
    functions = Column(JSON, nullable=True)
    classes = Column(JSON, nullable=True)
    imports = Column(JSON, nullable=True)
    risk_score = Column(Integer, default=0)
    risk_level = Column(String, default="LOW")
    changes_count = Column(Integer, default=0)

    repository = relationship("Repository", back_populates="files")


class RepoEndpoint(Base):
    __tablename__ = "repo_endpoints"

    id = Column(Integer, primary_key=True, index=True)
    repo_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), index=True, nullable=False)
    method = Column(String, nullable=False)
    path = Column(String, nullable=False)
    file_path = Column(String, nullable=False)

    repository = relationship("Repository", back_populates="endpoints")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    repo_id = Column(Integer, ForeignKey("repositories.id", ondelete="CASCADE"), index=True, nullable=False)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    files_referenced = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    repository = relationship("Repository", back_populates="chat_messages")
