module add8(input a0, input a1, input a2, input a3, input a4, input a5, input a6, input a7, input b0, input b1, input b2, input b3, input b4, input b5, input b6, input b7, input cin, output s0, output s1, output s2, output s3, output s4, output s5, output s6, output s7, output cout);
  assign {cout, s7, s6, s5, s4, s3, s2, s1, s0} = {a7, a6, a5, a4, a3, a2, a1, a0} + {b7, b6, b5, b4, b3, b2, b1, b0} + cin;
endmodule
