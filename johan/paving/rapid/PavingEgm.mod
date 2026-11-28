MODULE PavingEgm
    ! EGM joint streaming for the paving robot: the PC (paving/robot/egm.py, ros/gofa_egm_bridge.py)
    ! sends joint references over UDP, the robot follows them.
    !
    ! Needs on the controller:
    !   * option 3124-1 Externally Guided Motion (installed)
    !   * a "UDP Unicast Device" (Configuration > Communication) named as in egm_device below,
    !     with the PC's address and port 6510, followed by a controller restart
    ! Entry point: EgmMain (set the program pointer to it; not called "main" on purpose).

    ! Name of the UDP Unicast Device that points at the PC.
    PERS string egm_device := "PAVING_PC";
    ! Robot-side speed cap for EGM corrections, in degrees per second.
    PERS num egm_max_speed := 20;

    VAR egmident egm_id;
    VAR egmstate egm_st;
    ! Convergence window in degrees: the session counts as "arrived" inside it.
    CONST egm_minmax egm_cond := [-0.1, 0.1];

    PROC EgmMain()
        ! EGM must start from a standstill on a fine point.
        MoveAbsJ CJointT(), v50, fine, tool0;

        EGMReset egm_id;
        EGMGetId egm_id;
        egm_st := EGMGetState(egm_id);
        IF egm_st <= EGM_STATE_CONNECTED THEN
            EGMSetupUC ROB_1, egm_id, "default", egm_device \Joint \CommTimeout:=2;
        ENDIF

        EGMActJoint egm_id
            \J1:=egm_cond \J2:=egm_cond \J3:=egm_cond \J4:=egm_cond \J5:=egm_cond \J6:=egm_cond
            \MaxSpeedDeviation:=egm_max_speed;

        WHILE TRUE DO
            ! Runs until the robot has stayed on the PC's reference for CondTime seconds, then restarts.
            EGMRunJoint egm_id, EGM_STOP_HOLD \J1 \J2 \J3 \J4 \J5 \J6 \CondTime:=600 \RampInTime:=0.5;
        ENDWHILE

    ERROR
        IF ERRNO = ERR_UDPUC_COMM THEN
            TPWrite "EGM: no answer from the PC (" + egm_device + ")";
            WaitTime 1;
            TRYNEXT;
        ENDIF
    ENDPROC
ENDMODULE
