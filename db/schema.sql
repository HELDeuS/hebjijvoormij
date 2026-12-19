CREATE TABLE IF NOT EXISTS friends (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    email VARCHAR(255) UNIQUE,
    phone VARCHAR(50),
    password_hash VARCHAR(255),
    is_admin TINYINT(1) NOT NULL DEFAULT 0,
    is_super_admin TINYINT(1) NOT NULL DEFAULT 0,
    must_change_password TINYINT(1) NOT NULL DEFAULT 0,
    status ENUM('in_behandeling', 'actief', 'nonactief') NOT NULL DEFAULT 'actief',
    deactivation_reason TEXT,
    date_format VARCHAR(10) NOT NULL DEFAULT 'dmy',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS tools (
    id INT AUTO_INCREMENT PRIMARY KEY,
    owner_id INT NOT NULL,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    category VARCHAR(50),
    brand VARCHAR(100),
    model VARCHAR(100),
    image_path VARCHAR(255),
    not_lendable TINYINT(1) NOT NULL DEFAULT 0,
    not_lendable_reason VARCHAR(255),
    not_lendable_from DATE,
    not_lendable_until DATE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_owner_tool (owner_id, name),
    FOREIGN KEY (owner_id) REFERENCES friends(id)
);

CREATE TABLE IF NOT EXISTS loans (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tool_id INT NOT NULL,
    borrower_id INT NOT NULL,
    status ENUM('aangevraagd', 'uitgeleend', 'teruggekeerd', 'geweigerd') NOT NULL DEFAULT 'aangevraagd',
    note TEXT,
    date_from DATE,
    date_until DATE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    lent_at DATE,
    returned_at DATE,
    active_flag TINYINT GENERATED ALWAYS AS (
        CASE WHEN status IN ('aangevraagd', 'uitgeleend') THEN 1 END
    ) VIRTUAL,
    CONSTRAINT chk_loan_period_dates CHECK (
        date_from IS NULL OR date_until IS NULL OR date_until >= date_from
    ),
    CONSTRAINT chk_loan_return_dates CHECK (
        lent_at IS NULL OR returned_at IS NULL OR returned_at >= lent_at
    ),
    UNIQUE KEY uq_active_loan (tool_id, active_flag),
    FOREIGN KEY (tool_id) REFERENCES tools(id),
    FOREIGN KEY (borrower_id) REFERENCES friends(id)
);

CREATE TABLE IF NOT EXISTS tool_links (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tool_id INT NOT NULL,
    linked_tool_id INT NOT NULL,
    UNIQUE KEY uq_link (tool_id, linked_tool_id),
    FOREIGN KEY (tool_id) REFERENCES tools(id) ON DELETE CASCADE,
    FOREIGN KEY (linked_tool_id) REFERENCES tools(id) ON DELETE CASCADE
);


CREATE TABLE IF NOT EXISTS circles (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    created_by INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES friends(id)
);

CREATE TABLE IF NOT EXISTS circle_members (
    id INT AUTO_INCREMENT PRIMARY KEY,
    circle_id INT NOT NULL,
    friend_id INT NOT NULL,
    is_circle_admin TINYINT(1) NOT NULL DEFAULT 0,
    UNIQUE KEY uq_circle_member (circle_id, friend_id),
    FOREIGN KEY (circle_id) REFERENCES circles(id) ON DELETE CASCADE,
    FOREIGN KEY (friend_id) REFERENCES friends(id)
);

CREATE TABLE IF NOT EXISTS notifications (
    id INT AUTO_INCREMENT PRIMARY KEY,
    friend_id INT NOT NULL,
    type VARCHAR(30) NOT NULL,
    message TEXT NOT NULL,
    link VARCHAR(255),
    ref_id INT,
    is_read TINYINT(1) NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (friend_id) REFERENCES friends(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS conversations (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_low_id INT NOT NULL,
    user_high_id INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_message_at TIMESTAMP NULL DEFAULT NULL,
    UNIQUE KEY uq_conversation_pair (user_low_id, user_high_id),
    KEY idx_conversation_last_message (last_message_at),
    CONSTRAINT chk_conversation_pair CHECK (user_low_id <= user_high_id),
    FOREIGN KEY (user_low_id) REFERENCES friends(id) ON DELETE CASCADE,
    FOREIGN KEY (user_high_id) REFERENCES friends(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS conversation_participants (
    conversation_id INT NOT NULL,
    friend_id INT NOT NULL,
    archived_at TIMESTAMP NULL DEFAULT NULL,
    last_read_message_id INT NULL DEFAULT NULL,
    cleared_before_id INT NOT NULL DEFAULT 0,
    PRIMARY KEY (conversation_id, friend_id),
    KEY idx_participant_friend (friend_id, archived_at),
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
    FOREIGN KEY (friend_id) REFERENCES friends(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS messages (
    id INT AUTO_INCREMENT PRIMARY KEY,
    conversation_id INT NOT NULL,
    sender_id INT NOT NULL,
    recipient_id INT NOT NULL,
    body TEXT NOT NULL,
    reply_to_id INT NULL DEFAULT NULL,
    quoted_text TEXT NULL,
    is_read TINYINT(1) NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    KEY idx_messages_conversation (conversation_id, id),
    CONSTRAINT fk_messages_conversation FOREIGN KEY (conversation_id)
        REFERENCES conversations(id) ON DELETE CASCADE,
    CONSTRAINT fk_messages_reply FOREIGN KEY (reply_to_id)
        REFERENCES messages(id) ON DELETE SET NULL,
    FOREIGN KEY (sender_id) REFERENCES friends(id) ON DELETE CASCADE,
    FOREIGN KEY (recipient_id) REFERENCES friends(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS message_deletions (
    message_id INT NOT NULL,
    friend_id INT NOT NULL,
    deleted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (message_id, friend_id),
    FOREIGN KEY (message_id) REFERENCES messages(id) ON DELETE CASCADE,
    FOREIGN KEY (friend_id) REFERENCES friends(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS settings (
    id INT AUTO_INCREMENT PRIMARY KEY,
    `key` VARCHAR(50) NOT NULL UNIQUE,
    value VARCHAR(255) NOT NULL
);
