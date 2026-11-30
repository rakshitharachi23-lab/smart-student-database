CREATE DATABASE IF NOT EXISTS student_analytics;
USE student_analytics;

CREATE TABLE IF NOT EXISTS predictions (
    id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    student_id VARCHAR(50) NOT NULL,
    student_name VARCHAR(100),
    attendance DECIMAL(5,2),
    internal_marks DECIMAL(5,2),
    assignment_marks DECIMAL(5,2),
    previous_marks DECIMAL(5,2),
    study_hours DECIMAL(5,2),
    low_grade_subjects INT,
    completed_assignments INT,
    prediction VARCHAR(50) NOT NULL,
    confidence DECIMAL(5,2),
    created_at DATETIME NOT NULL
);
