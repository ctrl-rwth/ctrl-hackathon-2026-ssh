MODULE PavingServer
    ! Command server for the paving robot.
    ! The PC writes a command into the PERS variables below over RWS and then increments cmd_id.
    ! This loop executes the command, checks it against the workspace limits, and copies cmd_id to done_id.
    !
    ! cmd_type: 1 = move joint, 2 = move linear, 3 = vacuum on, 4 = vacuum off
    ! status:   0 = ok, 1 = busy, -1 = rejected (outside limits / unknown / no vacuum signal), -2 = error

    PERS num cmd_id := 0;
    PERS num cmd_type := 0;
    PERS robtarget cmd_target := [[600,0,600],[0,0,1,0],[0,0,0,0],[9E+09,9E+09,9E+09,9E+09,9E+09,9E+09]];
    PERS num cmd_speed := 50;
    PERS num done_id := 0;
    PERS num status := 0;
    PERS string status_msg := "";

    ! Name of the digital output that switches the vacuum, e.g. "ABB_Scalable_IO_0_DO1". Empty = no gripper yet.
    PERS string vacuum_signal := "";

    ! Workspace limits for the tool point, in mm in the robot base frame. The paving bed is on the
    ! robot's negative-x side (axis 1 near -170 deg). The bed lies below the Husky deck, so z >= 50 mm
    ! keeps the bare flange well above the sand. Lower lim_zmin only once the sand height is measured.
    PERS num lim_xmin := -1500;
    PERS num lim_xmax := -300;
    PERS num lim_ymin := -800;
    PERS num lim_ymax := 800;
    PERS num lim_zmin := 50;
    PERS num lim_zmax := 900;

    CONST num max_speed := 250;

    VAR signaldo do_vacuum;
    VAR bool has_vacuum := FALSE;
    VAR speeddata spd := [50,50,5000,1000];

    ! Entry point. Not called "main", so the module can sit next to the existing Wizard program.
    PROC PavingMain()
        ConfL\Off;
        has_vacuum := FALSE;
        IF vacuum_signal <> "" THEN
            AliasIO vacuum_signal, do_vacuum;
            has_vacuum := TRUE;
        ENDIF
        ! ignore a command that was left over from before the program started
        done_id := cmd_id;
        status := 0;
        status_msg := "ready";
        WHILE TRUE DO
            WaitUntil cmd_id <> done_id\PollRate:=0.02;
            status := 1;
            status_msg := "busy";
            TEST cmd_type
            CASE 1, 2:
                DoMove;
            CASE 3, 4:
                DoVacuum;
            DEFAULT:
                status := -1;
                status_msg := "unknown command";
            ENDTEST
            done_id := cmd_id;
        ENDWHILE
    ENDPROC

    PROC DoMove()
        IF NOT InLimits(cmd_target) THEN
            status := -1;
            status_msg := "target outside workspace limits";
            RETURN;
        ENDIF
        spd.v_tcp := cmd_speed;
        IF spd.v_tcp > max_speed spd.v_tcp := max_speed;
        IF spd.v_tcp < 1 spd.v_tcp := 1;
        IF cmd_type = 1 THEN
            MoveJ cmd_target, spd, fine, tool0\WObj:=wobj0;
        ELSE
            MoveL cmd_target, spd, fine, tool0\WObj:=wobj0;
        ENDIF
        status := 0;
        status_msg := "moved";
    ERROR
        status := -2;
        status_msg := "move error " + NumToStr(ERRNO, 0);
        RETURN;
    ENDPROC

    PROC DoVacuum()
        IF NOT has_vacuum THEN
            status := -1;
            status_msg := "no vacuum signal configured";
            RETURN;
        ENDIF
        IF cmd_type = 3 THEN
            SetDO do_vacuum, 1;
        ELSE
            SetDO do_vacuum, 0;
        ENDIF
        status := 0;
        status_msg := "vacuum set";
    ENDPROC

    FUNC bool InLimits(robtarget t)
        RETURN t.trans.x >= lim_xmin AND t.trans.x <= lim_xmax
           AND t.trans.y >= lim_ymin AND t.trans.y <= lim_ymax
           AND t.trans.z >= lim_zmin AND t.trans.z <= lim_zmax;
    ENDFUNC
ENDMODULE
